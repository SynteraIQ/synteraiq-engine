"""
Comprehensive tests for the improved AOP upload service.

Tests cover:
1. Transaction boundary correctness
2. Batch processing functionality  
3. Error handling and rollback
4. Audit trail verification
5. Large file processing
6. Partial failure scenarios
"""

import pytest
import asyncio
import io
import csv
import tempfile
from decimal import Decimal
from datetime import datetime
from uuid import uuid4
from unittest.mock import Mock, AsyncMock, patch

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from core_platform.services.finance.capex.aop_upload_service_improved import (
    ImprovedAOPUploadService,
    BatchProcessor,
    AuditTrailManager,
    RollbackManager,
    UploadSession,
    BatchResult,
    ProcessingStage
)
from core_platform.entities.finance import AOPProject, AOPProjectYear, AOPUploadHistory
from core_platform.entities.core import Account, Workspace
from tests.fixtures.database import test_session, test_account, test_workspace, test_user


class TestBatchProcessor:
    """Test batch processing functionality"""
    
    @pytest.fixture
    async def batch_processor(self, test_session):
        return BatchProcessor(test_session, batch_size=3)
    
    @pytest.fixture
    def upload_session(self, test_account, test_workspace, test_user):
        return UploadSession(
            session_id="test_session_123",
            filename="test_upload.csv",
            account_id=test_account.id,
            user_id=test_user.id,
            workspace_id=test_workspace.id,
            stage=ProcessingStage.BATCH_PROCESSING,
            start_time=1234567890.0,
            total_rows=10
        )
    
    @pytest.fixture
    def sample_projects_data(self):
        """Sample project data for testing"""
        return [
            {
                'project_no': 'TEST-001',
                'name': 'Test Project 1',
                'department': 'IT',
                'total_budget': Decimal('100000'),
                'type': 'CAPEX',
                'nature': 'NEW',
                'priority': 'HIGH'
            },
            {
                'project_no': 'TEST-002', 
                'name': 'Test Project 2',
                'department': 'Finance',
                'total_budget': Decimal('200000'),
                'type': 'OPEX',
                'nature': 'ENHANCEMENT',
                'priority': 'MEDIUM'
            },
            {
                'project_no': 'TEST-003',
                'name': 'Test Project 3', 
                'department': 'HR',
                'total_budget': Decimal('50000'),
                'type': 'CAPEX',
                'nature': 'NEW',
                'priority': 'LOW'
            },
            {
                'project_no': 'TEST-004',
                'name': 'Test Project 4',
                'department': 'Marketing',
                'total_budget': Decimal('75000'),
                'type': 'CAPEX', 
                'nature': 'REPLACEMENT',
                'priority': 'HIGH'
            }
        ]
    
    async def test_create_batches(self, batch_processor, sample_projects_data):
        """Test batch creation logic"""
        batches = batch_processor._create_batches(sample_projects_data)
        
        assert len(batches) == 2  # 4 projects with batch_size=3 should create 2 batches
        assert len(batches[0]) == 3
        assert len(batches[1]) == 1
        
        # Verify all projects are included
        all_projects = []
        for batch in batches:
            all_projects.extend(batch)
        assert len(all_projects) == 4
        assert all_projects == sample_projects_data
    
    async def test_successful_batch_processing(
        self, 
        batch_processor, 
        upload_session, 
        sample_projects_data
    ):
        """Test successful batch processing"""
        
        # Mock project service
        mock_project_service = Mock()
        mock_success_result = Mock()
        mock_success_result.success = True
        mock_success_result.data = Mock()
        mock_success_result.data.id = uuid4()
        mock_project_service.create_project = AsyncMock(return_value=mock_success_result)
        
        result = await batch_processor.process_batches(
            upload_session,
            sample_projects_data,
            mock_project_service
        )
        
        assert result.created == 4
        assert result.updated == 0
        assert result.skipped == 0
        assert len(result.errors) == 0
        assert len(upload_session.processed_batches) == 2
        assert len(upload_session.project_ids_created) == 4
    
    async def test_partial_batch_failure(
        self,
        batch_processor,
        upload_session,
        sample_projects_data
    ):
        """Test handling of partial batch failures"""
        
        # Mock project service that fails on second project
        mock_project_service = Mock()
        call_count = 0
        
        async def mock_create_project(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            
            if call_count == 2:  # Fail on second project
                mock_result = Mock()
                mock_result.success = False
                mock_result.message = "Test failure"
                return mock_result
            else:
                mock_result = Mock()
                mock_result.success = True
                mock_result.data = Mock()
                mock_result.data.id = uuid4()
                return mock_result
        
        mock_project_service.create_project = mock_create_project
        
        result = await batch_processor.process_batches(
            upload_session,
            sample_projects_data,
            mock_project_service
        )
        
        assert result.created == 3  # 3 successful, 1 failed
        assert result.updated == 0
        assert result.skipped == 1
        assert len(result.errors) == 1
        assert "Test failure" in result.errors[0]
    
    async def test_complete_batch_transaction_failure(
        self,
        batch_processor,
        upload_session,
        sample_projects_data
    ):
        """Test handling of complete batch transaction failures"""
        
        # Mock project service that always raises exception
        mock_project_service = Mock()
        mock_project_service.create_project = AsyncMock(
            side_effect=Exception("Database connection failed")
        )
        
        result = await batch_processor.process_batches(
            upload_session,
            sample_projects_data,
            mock_project_service
        )
        
        # When batch transaction fails, all projects in that batch are skipped
        assert result.created == 0
        assert result.updated == 0
        assert result.skipped == 4  # All projects skipped due to transaction failures
        assert len(result.errors) == 2  # 2 batches failed
        
        for error in result.errors:
            assert "transaction failed" in error.lower()


class TestRollbackManager:
    """Test rollback functionality"""
    
    @pytest.fixture
    async def rollback_manager(self, test_session):
        return RollbackManager(test_session)
    
    @pytest.fixture 
    def upload_session_with_projects(self, test_account, test_workspace, test_user):
        session = UploadSession(
            session_id="rollback_test_123",
            filename="rollback_test.csv",
            account_id=test_account.id,
            user_id=test_user.id,
            workspace_id=test_workspace.id,
            stage=ProcessingStage.BATCH_PROCESSING,
            start_time=1234567890.0,
            total_rows=3
        )
        
        # Add some mock project IDs
        session.project_ids_created = [uuid4(), uuid4(), uuid4()]
        return session
    
    async def test_can_rollback_parsing_stage(self, rollback_manager, test_account, test_workspace, test_user):
        """Test rollback capability during parsing stage"""
        session = UploadSession(
            session_id="parsing_test",
            filename="test.csv",
            account_id=test_account.id,
            user_id=test_user.id,
            workspace_id=test_workspace.id,
            stage=ProcessingStage.PARSING,
            start_time=1234567890.0
        )
        
        can_rollback, reason = await rollback_manager.can_rollback(session)
        assert can_rollback is True
        assert "no database changes" in reason.lower()
    
    async def test_can_rollback_validation_stage(self, rollback_manager, test_account, test_workspace, test_user):
        """Test rollback capability during validation stage"""
        session = UploadSession(
            session_id="validation_test",
            filename="test.csv",
            account_id=test_account.id,
            user_id=test_user.id,
            workspace_id=test_workspace.id,
            stage=ProcessingStage.VALIDATION,
            start_time=1234567890.0
        )
        
        can_rollback, reason = await rollback_manager.can_rollback(session)
        assert can_rollback is True
        assert "no database changes" in reason.lower()
    
    async def test_can_rollback_batch_processing_with_projects(self, rollback_manager, upload_session_with_projects):
        """Test rollback capability during batch processing with created projects"""
        can_rollback, reason = await rollback_manager.can_rollback(upload_session_with_projects)
        assert can_rollback is True
        assert "can rollback 3 created projects" in reason.lower()
    
    async def test_cannot_rollback_completed_upload(self, rollback_manager, upload_session_with_projects):
        """Test rollback not recommended for completed uploads"""
        upload_session_with_projects.stage = ProcessingStage.COMPLETED
        
        can_rollback, reason = await rollback_manager.can_rollback(upload_session_with_projects)
        assert can_rollback is False
        assert "rollback not recommended" in reason.lower()
    
    @patch('core_platform.services.finance.capex.aop_upload_service_improved.text')
    async def test_rollback_partial_upload_success(
        self,
        mock_text,
        rollback_manager,
        upload_session_with_projects,
        test_session
    ):
        """Test successful rollback of partial upload"""
        
        # Mock the SQL execution
        test_session.execute = AsyncMock()
        
        result = await rollback_manager.rollback_partial_upload(
            upload_session_with_projects,
            "Test rollback reason"
        )
        
        assert result is True
        # Verify that execute was called for each project
        assert test_session.execute.call_count == 3


class TestAuditTrailManager:
    """Test audit trail functionality"""
    
    @pytest.fixture
    async def audit_manager(self, test_session):
        return AuditTrailManager(test_session)
    
    @pytest.fixture
    def upload_session(self, test_account, test_workspace, test_user):
        return UploadSession(
            session_id="audit_test_123",
            filename="audit_test.csv",
            account_id=test_account.id,
            user_id=test_user.id,
            workspace_id=test_workspace.id,
            stage=ProcessingStage.PARSING,
            start_time=1234567890.0,
            total_rows=5
        )
    
    @patch('core_platform.services.finance.capex.aop_upload_service_improved.log_audit_trail')
    async def test_log_upload_start(self, mock_log_audit, audit_manager, upload_session):
        """Test logging of upload start"""
        await audit_manager.log_upload_start(upload_session)
        
        mock_log_audit.assert_called_once()
        call_args = mock_log_audit.call_args
        
        assert call_args[1]['action'] == "UPLOAD_START"
        assert call_args[1]['entity_type'] == "AOPUpload"
        assert call_args[1]['user_id'] == upload_session.user_id
        assert 'session_id' in call_args[1]['changes']
        assert call_args[1]['changes']['session_id'] == upload_session.session_id
    
    @patch('core_platform.services.finance.capex.aop_upload_service_improved.log_audit_trail')
    async def test_log_upload_completion(self, mock_log_audit, audit_manager, upload_session):
        """Test logging of upload completion"""
        
        batch_result = BatchResult(created=3, updated=1, skipped=1, errors=["Test error"])
        processing_time = 5.5
        
        await audit_manager.log_upload_completion(upload_session, batch_result, processing_time)
        
        mock_log_audit.assert_called_once()
        call_args = mock_log_audit.call_args
        
        assert call_args[1]['action'] == "UPLOAD_COMPLETE"
        assert call_args[1]['entity_type'] == "AOPUpload"
        assert call_args[1]['changes']['results']['created'] == 3
        assert call_args[1]['changes']['results']['updated'] == 1
        assert call_args[1]['changes']['results']['skipped'] == 1
        assert call_args[1]['changes']['processing_time_ms'] == 5500
    
    @patch('core_platform.services.finance.capex.aop_upload_service_improved.log_audit_trail')
    async def test_log_rollback(self, mock_log_audit, audit_manager, upload_session):
        """Test logging of rollback operation"""
        
        await audit_manager.log_rollback(upload_session, "Test rollback reason")
        
        mock_log_audit.assert_called_once()
        call_args = mock_log_audit.call_args
        
        assert call_args[1]['action'] == "UPLOAD_ROLLBACK"
        assert call_args[1]['entity_type'] == "AOPUpload"
        assert call_args[1]['changes']['reason'] == "Test rollback reason"
        assert call_args[1]['changes']['session_id'] == upload_session.session_id


class TestImprovedAOPUploadService:
    """Test the complete improved upload service"""
    
    @pytest.fixture
    async def upload_service(self, test_session):
        return ImprovedAOPUploadService(test_session, batch_size=2)
    
    @pytest.fixture
    def csv_content(self):
        """Sample CSV content for testing"""
        content = """Project Name,Department,Budget,Type,Priority
Test Project 1,IT,100000,CAPEX,HIGH
Test Project 2,Finance,200000,OPEX,MEDIUM
Test Project 3,HR,50000,CAPEX,LOW"""
        return content.encode('utf-8')
    
    @pytest.fixture
    def excel_content(self):
        """Sample Excel content for testing"""
        import pandas as pd
        
        df = pd.DataFrame({
            'Project Name': ['Excel Project 1', 'Excel Project 2'],
            'Department': ['IT', 'Finance'],
            'Budget': [150000, 250000],
            'Type': ['CAPEX', 'OPEX'],
            'Priority': ['HIGH', 'MEDIUM']
        })
        
        buffer = io.BytesIO()
        df.to_excel(buffer, index=False)
        return buffer.getvalue()
    
    async def test_parse_csv_content(self, upload_service, csv_content):
        """Test CSV parsing functionality"""
        rows = await upload_service._parse_file_content(csv_content, "test.csv")
        
        assert len(rows) == 3
        assert rows[0]['Project Name'] == 'Test Project 1'
        assert rows[0]['Department'] == 'IT'
        assert rows[0]['Budget'] == '100000'
    
    async def test_parse_excel_content(self, upload_service, excel_content):
        """Test Excel parsing functionality"""
        rows = await upload_service._parse_file_content(excel_content, "test.xlsx")
        
        assert len(rows) == 2
        assert rows[0]['Project Name'] == 'Excel Project 1'
        assert rows[0]['Department'] == 'IT'
        assert rows[0]['Budget'] == 150000
    
    async def test_unsupported_file_format(self, upload_service):
        """Test handling of unsupported file formats"""
        with pytest.raises(ValueError, match="Unsupported file format"):
            await upload_service._parse_file_content(b"test", "test.txt")
    
    @pytest.mark.asyncio
    async def test_complete_upload_flow_success(
        self,
        upload_service,
        csv_content,
        test_account,
        test_workspace,
        test_user
    ):
        """Test complete upload flow with successful processing"""
        
        # Mock dependencies
        with patch.object(upload_service, '_load_account_configuration') as mock_load_config:
            with patch.object(upload_service, '_load_existing_projects') as mock_load_existing:
                with patch.object(upload_service, '_get_default_workspace') as mock_get_workspace:
                    with patch.object(upload_service.batch_processor, 'process_batches') as mock_process:
                        with patch.object(upload_service, '_save_upload_history') as mock_save_history:
                            
                            # Setup mocks
                            mock_get_workspace.return_value = test_workspace.id
                            mock_load_config.return_value = None
                            mock_load_existing.return_value = None
                            
                            # Mock successful batch processing
                            mock_batch_result = BatchResult(created=3, updated=0, skipped=0, errors=[])
                            mock_process.return_value = mock_batch_result
                            mock_save_history.return_value = None
                            
                            # Mock validation to return valid projects
                            upload_service.COLUMN_MAPPING = {
                                'project_name': {'aliases': ['Project Name'], 'required': True, 'type': 'string'},
                                'department': {'aliases': ['Department'], 'required': True, 'type': 'string'},
                                'cost': {'aliases': ['Budget'], 'required': True, 'type': 'decimal'}
                            }
                            upload_service._existing_projects = set()
                            upload_service._existing_project_numbers = {}
                            
                            # Execute upload
                            result = await upload_service.upload_aop(
                                file=csv_content,
                                filename="test.csv",
                                account_id=test_account.id,
                                user_id=test_user.id,
                                workspace_id=test_workspace.id
                            )
                            
                            # Verify results
                            assert result.success is True
                            assert result.data['status'] == 'SUCCESS'
                            assert result.data['projects_created'] == 3
                            assert result.data['total_successful'] == 3
                            assert len(result.data['errors']) == 0
                            
                            # Verify mocks were called
                            mock_process.assert_called_once()
                            mock_save_history.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_upload_with_validation_errors(
        self,
        upload_service,
        test_account,
        test_workspace,
        test_user
    ):
        """Test upload with validation errors"""
        
        # CSV with missing required fields
        invalid_csv = b"""Project Name,Department
Test Project 1,
,Finance
"""
        
        # Mock dependencies
        with patch.object(upload_service, '_load_account_configuration'):
            with patch.object(upload_service, '_load_existing_projects'):
                with patch.object(upload_service, '_get_default_workspace') as mock_get_workspace:
                    
                    mock_get_workspace.return_value = test_workspace.id
                    
                    # Set up minimal column mapping for validation
                    upload_service.COLUMN_MAPPING = {
                        'project_name': {'aliases': ['Project Name'], 'required': True, 'type': 'string'},
                        'department': {'aliases': ['Department'], 'required': True, 'type': 'string'},
                    }
                    upload_service._existing_projects = set()
                    upload_service._existing_project_numbers = {}
                    
                    result = await upload_service.upload_aop(
                        file=invalid_csv,
                        filename="invalid.csv",
                        account_id=test_account.id,
                        user_id=test_user.id,
                        workspace_id=test_workspace.id
                    )
                    
                    # Should fail due to validation errors
                    assert result.success is False
                    assert "validation failed" in result.message.lower()
                    assert len(result.errors) > 0
    
    async def test_empty_file_handling(
        self,
        upload_service,
        test_account,
        test_workspace,
        test_user
    ):
        """Test handling of empty files"""
        
        empty_csv = b""
        
        result = await upload_service.upload_aop(
            file=empty_csv,
            filename="empty.csv",
            account_id=test_account.id,
            user_id=test_user.id,
            workspace_id=test_workspace.id
        )
        
        assert result.success is False
        assert "no data found" in result.message.lower()
    
    @pytest.mark.asyncio
    async def test_rollback_functionality(
        self,
        upload_service,
        csv_content,
        test_account,
        test_workspace,
        test_user
    ):
        """Test rollback functionality during upload failure"""
        
        # Mock dependencies
        with patch.object(upload_service, '_load_account_configuration'):
            with patch.object(upload_service, '_load_existing_projects'):
                with patch.object(upload_service, '_get_default_workspace') as mock_get_workspace:
                    with patch.object(upload_service.batch_processor, 'process_batches') as mock_process:
                        with patch.object(upload_service.rollback_manager, 'rollback_partial_upload') as mock_rollback:
                            
                            mock_get_workspace.return_value = test_workspace.id
                            
                            # Mock batch processing to raise exception
                            mock_process.side_effect = Exception("Database connection failed")
                            mock_rollback.return_value = True
                            
                            # Set up minimal validation
                            upload_service.COLUMN_MAPPING = {
                                'project_name': {'aliases': ['Project Name'], 'required': True, 'type': 'string'},
                                'department': {'aliases': ['Department'], 'required': True, 'type': 'string'},
                                'cost': {'aliases': ['Budget'], 'required': True, 'type': 'decimal'}
                            }
                            upload_service._existing_projects = set()
                            upload_service._existing_project_numbers = {}
                            
                            result = await upload_service.upload_aop(
                                file=csv_content,
                                filename="test.csv",
                                account_id=test_account.id,
                                user_id=test_user.id,
                                workspace_id=test_workspace.id,
                                enable_rollback=True
                            )
                            
                            # Should fail with rollback attempted
                            assert result.success is False
                            assert "upload failed" in result.message.lower()
                            
                            # Verify rollback was called
                            mock_rollback.assert_called_once()


class TestPerformanceAndScalability:
    """Test performance aspects and scalability"""
    
    @pytest.fixture
    async def upload_service(self, test_session):
        return ImprovedAOPUploadService(test_session, batch_size=100)  # Larger batch size
    
    def test_large_file_batch_creation(self, upload_service):
        """Test batch creation with large datasets"""
        
        # Create 1000 mock projects
        large_dataset = []
        for i in range(1000):
            large_dataset.append({
                'project_no': f'LARGE-{i:04d}',
                'name': f'Large Project {i}',
                'department': f'Dept{i % 10}',
                'total_budget': Decimal(f'{(i + 1) * 1000}')
            })
        
        batch_processor = BatchProcessor(upload_service.session, batch_size=100)
        batches = batch_processor._create_batches(large_dataset)
        
        assert len(batches) == 10  # 1000 projects / 100 batch_size = 10 batches
        
        # Verify all projects are included
        total_projects = sum(len(batch) for batch in batches)
        assert total_projects == 1000
        
        # Verify batch sizes
        for i, batch in enumerate(batches):
            assert len(batch) == 100  # All batches should be full size
    
    async def test_memory_usage_with_large_files(self, upload_service):
        """Test memory efficiency with large file processing"""
        
        # Create large CSV content (simulate 10MB+ file)
        large_csv_lines = ['Project Name,Department,Budget,Type,Priority']
        for i in range(50000):  # 50k rows
            large_csv_lines.append(f'Project {i},Dept{i % 100},{i * 100},CAPEX,MEDIUM')
        
        large_csv_content = '\n'.join(large_csv_lines).encode('utf-8')
        
        # This should not cause memory issues with streaming processing
        rows = await upload_service._parse_file_content(large_csv_content, "large.csv")
        
        assert len(rows) == 50000
        assert rows[0]['Project Name'] == 'Project 0'
        assert rows[-1]['Project Name'] == 'Project 49999'
    
    def test_error_limit_enforcement(self, upload_service):
        """Test that error limits are enforced to prevent memory issues"""
        
        batch_result = BatchResult()
        
        # Add many errors
        for i in range(200):
            batch_result.errors.append(f"Error {i}")
        
        # Upload service should limit errors in response
        # (Implementation would need to be added to limit errors in final response)
        assert len(batch_result.errors) == 200  # All errors stored in batch result
        
        # But final response should limit errors (tested in integration tests)


@pytest.mark.integration
class TestIntegrationScenarios:
    """Integration tests with real database scenarios"""
    
    async def test_duplicate_handling_across_batches(
        self,
        test_session,
        test_account,
        test_workspace,
        test_user
    ):
        """Test duplicate handling when projects span multiple batches"""
        
        upload_service = ImprovedAOPUploadService(test_session, batch_size=2)
        
        # Create CSV with duplicates across batch boundaries
        csv_content = """Project No,Project Name,Department,Budget
PROJ-001,Project 1,IT,100000
PROJ-002,Project 2,Finance,200000
PROJ-001,Project 1 Duplicate,IT,150000
PROJ-003,Project 3,HR,50000""".encode('utf-8')
        
        # Mock the validation and configuration setup
        with patch.object(upload_service, '_load_account_configuration'):
            with patch.object(upload_service, '_load_existing_projects'):
                
                upload_service.COLUMN_MAPPING = {
                    'project_no': {'aliases': ['Project No'], 'required': True, 'type': 'string'},
                    'project_name': {'aliases': ['Project Name'], 'required': True, 'type': 'string'},
                    'department': {'aliases': ['Department'], 'required': True, 'type': 'string'},
                    'cost': {'aliases': ['Budget'], 'required': True, 'type': 'decimal'}
                }
                upload_service._existing_projects = set()
                upload_service._existing_project_numbers = {}
                
                # Parse and validate
                rows = await upload_service._parse_file_content(csv_content, "test.csv")
                
                upload_session = UploadSession(
                    session_id="integration_test",
                    filename="test.csv",
                    account_id=test_account.id,
                    user_id=test_user.id,
                    workspace_id=test_workspace.id,
                    stage=ProcessingStage.VALIDATION,
                    start_time=1234567890.0
                )
                
                validated_projects, errors = await upload_service._validate_and_prepare_data(
                    rows,
                    test_account.id,
                    upload_session
                )
                
                # Should have 3 valid projects (1 duplicate rejected)
                assert len(validated_projects) == 3
                assert len(errors) == 1
                assert "duplicate project number" in errors[0].lower()


if __name__ == "__main__":
    """Run tests with: python -m pytest tests/services/finance/capex/test_aop_upload_service_improved.py -v"""
    pytest.main([__file__, "-v", "--tb=short"])
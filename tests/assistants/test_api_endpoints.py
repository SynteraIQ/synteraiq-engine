"""
API Endpoint Tests for SynteraIQ CapEx MVP

Tests the FastAPI endpoints to ensure they work correctly with the agent system.
"""

import asyncio
import json
import requests
import tempfile
from typing import Dict, Any
from datetime import datetime


class CapExAPITester:
    """Test suite for CapEx API endpoints"""
    
    def __init__(self, base_url: str = "http://localhost:8000"):
        self.base_url = base_url
        self.test_results = {}
    
    def test_health_endpoint(self) -> Dict[str, Any]:
        """Test the health check endpoint"""
        print("🏥 Testing Health Check Endpoint...")
        
        try:
            response = requests.get(f"{self.base_url}/api/v2/capex/health", timeout=30)
            
            if response.status_code == 200:
                data = response.json()
                print(f"   ✅ Health: {data.get('status', 'unknown')}")
                print(f"   🤖 Agents: {data.get('agents_registered', 0)}")
                print(f"   ⚡ Response time: {data.get('response_time_ms', 0):.1f}ms")
                return {"success": True, "data": data}
            else:
                print(f"   ❌ Health check failed: {response.status_code}")
                return {"success": False, "error": f"HTTP {response.status_code}"}
                
        except requests.exceptions.RequestException as e:
            print(f"   ❌ Connection failed: {e}")
            return {"success": False, "error": str(e)}
    
    def test_agent_status_endpoint(self) -> Dict[str, Any]:
        """Test the agent status endpoint"""
        print("\n🤖 Testing Agent Status Endpoint...")
        
        try:
            response = requests.get(f"{self.base_url}/api/v2/capex/agents/status", timeout=30)
            
            if response.status_code == 200:
                agents = response.json()
                print(f"   ✅ Found {len(agents)} active agents")
                
                for agent in agents[:3]:  # Show first 3 agents
                    print(f"   🔧 {agent.get('agent_name', 'unknown')}: "
                          f"{len(agent.get('capabilities', []))} capabilities")
                
                return {"success": True, "agent_count": len(agents)}
            else:
                print(f"   ❌ Status check failed: {response.status_code}")
                return {"success": False, "error": f"HTTP {response.status_code}"}
                
        except requests.exceptions.RequestException as e:
            print(f"   ❌ Connection failed: {e}")
            return {"success": False, "error": str(e)}
    
    def test_auto_fill_endpoint(self) -> Dict[str, Any]:
        """Test the main auto-fill endpoint"""
        print("\n📝 Testing Auto-Fill Endpoint...")
        
        test_request = {
            "user_context": """
            Software Development Project: Customer Management System
            
            We need a new CRM system to replace our legacy database.
            Budget estimate: $750,000
            Expected benefits: $200,000 annual savings
            Timeline: 12 months
            Department: Information Technology
            """
        }
        
        try:
            response = requests.post(
                f"{self.base_url}/api/v2/capex/auto-fill",
                json=test_request,
                headers={"Content-Type": "application/json"},
                timeout=60
            )
            
            if response.status_code == 200:
                data = response.json()
                form = data.get('capex_form', {})
                
                print(f"   ✅ Form generated successfully")
                print(f"   💰 Estimated Cost: ${form.get('estimated_cost', 0):,.0f}")
                print(f"   📈 ROI: {form.get('roi_percentage', 0):.1f}%")
                print(f"   🎯 Confidence: {data.get('overall_confidence', 0):.2f}")
                print(f"   ⏱️ Processing: {data.get('processing_time', 0):.2f}s")
                print(f"   ✅ Steps: {len(data.get('completed_steps', []))}/6")
                
                return {
                    "success": True,
                    "confidence": data.get('overall_confidence', 0),
                    "processing_time": data.get('processing_time', 0),
                    "form_fields": len([v for v in form.values() if v])
                }
            else:
                print(f"   ❌ Auto-fill failed: {response.status_code}")
                try:
                    error_data = response.json()
                    print(f"   📝 Error: {error_data.get('detail', 'Unknown error')}")
                except:
                    print(f"   📝 Response: {response.text[:200]}")
                return {"success": False, "error": f"HTTP {response.status_code}"}
                
        except requests.exceptions.RequestException as e:
            print(f"   ❌ Connection failed: {e}")
            return {"success": False, "error": str(e)}
    
    def test_auto_fill_with_files_endpoint(self) -> Dict[str, Any]:
        """Test the auto-fill with files endpoint"""
        print("\n📄 Testing Auto-Fill with Files Endpoint...")
        
        # Create a temporary test file
        test_content = """
        Project Proposal: ERP System Upgrade
        Proposal ID: ERP-2024-001
        
        Total Cost: $1,200,000
        Implementation: 18 months
        Annual savings: $300,000
        ROI: 25%
        
        Technical Requirements:
        - Cloud-based deployment
        - Integration with existing systems
        - User training and support
        """
        
        try:
            with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as temp_file:
                temp_file.write(test_content)
                temp_file_path = temp_file.name
            
            # Prepare the multipart form data
            with open(temp_file_path, 'rb') as f:
                files = {
                    'files': ('project_proposal.txt', f, 'text/plain')
                }
                data = {
                    'user_context': 'ERP system modernization project for improved efficiency'
                }
                
                response = requests.post(
                    f"{self.base_url}/api/v2/capex/auto-fill-with-files",
                    files=files,
                    data=data,
                    timeout=60
                )
            
            if response.status_code == 200:
                result = response.json()
                form = result.get('capex_form', {})
                
                print(f"   ✅ Form generated with file context")
                print(f"   📋 Proposal: {form.get('proposal_number', 'N/A')}")
                print(f"   💰 Cost: ${form.get('estimated_cost', 0):,.0f}")
                print(f"   🎯 Confidence: {result.get('overall_confidence', 0):.2f}")
                print(f"   ⏱️ Processing: {result.get('processing_time', 0):.2f}s")
                
                return {
                    "success": True,
                    "confidence": result.get('overall_confidence', 0),
                    "has_proposal": form.get('proposal_number', '') != ''
                }
            else:
                print(f"   ❌ File upload failed: {response.status_code}")
                try:
                    error_data = response.json()
                    print(f"   📝 Error: {error_data.get('detail', 'Unknown error')}")
                except:
                    print(f"   📝 Response: {response.text[:200]}")
                return {"success": False, "error": f"HTTP {response.status_code}"}
                
        except requests.exceptions.RequestException as e:
            print(f"   ❌ Connection failed: {e}")
            return {"success": False, "error": str(e)}
        except Exception as e:
            print(f"   ❌ Test setup failed: {e}")
            return {"success": False, "error": str(e)}
    
    def test_individual_agent_execution(self) -> Dict[str, Any]:
        """Test individual agent execution endpoint"""
        print("\n🔧 Testing Individual Agent Execution...")
        
        test_data = {
            "user_context_text": "Manufacturing equipment purchase for $500,000",
            "files": []
        }
        
        try:
            response = requests.post(
                f"{self.base_url}/api/v2/capex/agents/cost_extractor/execute",
                json=test_data,
                headers={"Content-Type": "application/json"},
                timeout=30
            )
            
            if response.status_code == 200:
                result = response.json()
                
                print(f"   ✅ Agent executed successfully")
                print(f"   🎯 Confidence: {result.get('confidence', 0):.2f}")
                print(f"   ⏱️ Processing: {result.get('processing_time_ms', 0):.1f}ms")
                print(f"   📊 Output keys: {len(result.get('output_data', {}))}")
                
                return {
                    "success": result.get('success', False),
                    "confidence": result.get('confidence', 0),
                    "processing_time": result.get('processing_time_ms', 0)
                }
            else:
                print(f"   ❌ Agent execution failed: {response.status_code}")
                return {"success": False, "error": f"HTTP {response.status_code}"}
                
        except requests.exceptions.RequestException as e:
            print(f"   ❌ Connection failed: {e}")
            return {"success": False, "error": str(e)}
    
    def test_error_handling(self) -> Dict[str, Any]:
        """Test API error handling"""
        print("\n⚠️ Testing Error Handling...")
        
        # Test with invalid request
        invalid_request = {
            "user_context": "too short"  # Should fail validation
        }
        
        try:
            response = requests.post(
                f"{self.base_url}/api/v2/capex/auto-fill",
                json=invalid_request,
                headers={"Content-Type": "application/json"},
                timeout=30
            )
            
            if response.status_code == 422:  # Validation error expected
                print(f"   ✅ Validation error handled correctly")
                return {"success": True, "error_handled": True}
            elif response.status_code == 400:
                print(f"   ✅ Bad request handled correctly")
                return {"success": True, "error_handled": True}
            else:
                print(f"   ⚠️ Unexpected response: {response.status_code}")
                return {"success": False, "unexpected_response": response.status_code}
                
        except requests.exceptions.RequestException as e:
            print(f"   ❌ Connection failed: {e}")
            return {"success": False, "error": str(e)}
    
    def run_all_tests(self):
        """Run all API tests"""
        print("🚀 SynteraIQ CapEx MVP - API Endpoint Tests")
        print("=" * 60)
        
        # Run all tests
        test_methods = [
            ("Health Check", self.test_health_endpoint),
            ("Agent Status", self.test_agent_status_endpoint),
            ("Auto-Fill Basic", self.test_auto_fill_endpoint),
            ("Auto-Fill with Files", self.test_auto_fill_with_files_endpoint),
            ("Individual Agent", self.test_individual_agent_execution),
            ("Error Handling", self.test_error_handling)
        ]
        
        for test_name, test_method in test_methods:
            try:
                result = test_method()
                self.test_results[test_name] = result
            except Exception as e:
                print(f"   ❌ Test failed with exception: {e}")
                self.test_results[test_name] = {"success": False, "error": str(e)}
        
        # Print summary
        self._print_test_summary()
    
    def _print_test_summary(self):
        """Print final test summary"""
        print("\n" + "=" * 60)
        print("📊 API TEST SUMMARY")
        print("=" * 60)
        
        total_tests = len(self.test_results)
        passed_tests = sum(1 for result in self.test_results.values() if result.get("success", False))
        
        print(f"🎯 Overall Results: {passed_tests}/{total_tests} tests passed")
        print(f"📈 Success Rate: {(passed_tests/total_tests)*100:.1f}%")
        
        print(f"\n📋 Test Details:")
        for test_name, result in self.test_results.items():
            status = "✅" if result.get("success", False) else "❌"
            print(f"   {test_name:20} {status}")
            
            if not result.get("success", False) and "error" in result:
                error_msg = result["error"][:50] + "..." if len(result["error"]) > 50 else result["error"]
                print(f"      Error: {error_msg}")
        
        if passed_tests == total_tests:
            print(f"\n🎉 ALL API TESTS PASSED!")
            print(f"🚀 FastAPI endpoints are production-ready!")
        elif passed_tests >= total_tests * 0.8:
            print(f"\n✅ Most API tests passed! System is largely functional.")
        else:
            print(f"\n⚠️ Several API tests failed. Check endpoint configuration.")
            print(f"💡 Make sure the FastAPI server is running on {self.base_url}")


def main():
    """Main test function - tests against local server or provides instructions"""
    print("🌐 CapEx API Endpoint Testing")
    print("=" * 40)
    
    # Check if we should test against a running server
    try:
        # Quick connectivity test
        response = requests.get("http://localhost:8000/docs", timeout=5)
        if response.status_code == 200:
            print("✅ Detected running FastAPI server at localhost:8000")
            print("🧪 Running API tests...")
            tester = CapExAPITester()
            tester.run_all_tests()
        else:
            print("⚠️ Server responded but not expected FastAPI docs")
            print("🧪 Attempting API tests anyway...")
            tester = CapExAPITester()
            tester.run_all_tests()
    
    except requests.exceptions.RequestException:
        print("❌ No FastAPI server detected at localhost:8000")
        print("\n📝 To test the API endpoints, start the server:")
        print("   1. cd /Users/sudha/GMR/CapEX/synteraiq-engine")
        print("   2. uvicorn apps.api.main:app --reload --port 8000")
        print("   3. Run this test script again")
        print("\n🌐 API Documentation will be available at:")
        print("   http://localhost:8000/docs")
        print("   http://localhost:8000/redoc")
        
        print("\n🧪 Available Endpoints:")
        endpoints = [
            "GET /api/v2/capex/health - Health check",
            "GET /api/v2/capex/agents/status - Agent status",
            "POST /api/v2/capex/auto-fill - Generate CapEx form",
            "POST /api/v2/capex/auto-fill-with-files - Generate with files",
            "POST /api/v2/capex/agents/{type}/execute - Execute individual agent"
        ]
        for endpoint in endpoints:
            print(f"   • {endpoint}")


if __name__ == "__main__":
    main()
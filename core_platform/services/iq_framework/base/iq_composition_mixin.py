"""
IQ Composition Mixin

Provides functionality for composing multiple IQ services into complex workflows.
"""

from __future__ import annotations
from typing import List, Dict, Any, Optional, Type, Union
from abc import ABC

from .base_iq_service import BaseIQService
from .iq_service_protocols import IQResult, IQContext, IQComposableProtocol


class IQCompositionMixin(ABC):
    """
    Mixin for composing IQ services.
    
    Provides functionality to combine multiple IQ services into
    complex workflows and pipelines.
    """
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._composed_services: List[BaseIQService] = []
        self._service_pipeline: List[str] = []
    
    def add_service(self, service: BaseIQService, position: Optional[int] = None) -> None:
        """
        Add a service to the composition.
        
        Args:
            service: IQ service to add
            position: Position in pipeline (None for end)
        """
        if position is None:
            self._composed_services.append(service)
            self._service_pipeline.append(service.__class__.__name__)
        else:
            self._composed_services.insert(position, service)
            self._service_pipeline.insert(position, service.__class__.__name__)
    
    def remove_service(self, service_name: str) -> bool:
        """
        Remove a service from the composition.
        
        Args:
            service_name: Name of service to remove
            
        Returns:
            True if service was removed, False if not found
        """
        for i, service in enumerate(self._composed_services):
            if service.__class__.__name__ == service_name:
                self._composed_services.pop(i)
                self._service_pipeline.pop(i)
                return True
        return False
    
    def get_service(self, service_name: str) -> Optional[BaseIQService]:
        """
        Get a service by name.
        
        Args:
            service_name: Name of service to get
            
        Returns:
            Service instance or None if not found
        """
        for service in self._composed_services:
            if service.__class__.__name__ == service_name:
                return service
        return None
    
    def get_pipeline(self) -> List[str]:
        """
        Get the current service pipeline.
        
        Returns:
            List of service names in execution order
        """
        return self._service_pipeline.copy()
    
    async def execute_pipeline(
        self, 
        input_data: Any, 
        context: IQContext,
        stop_on_error: bool = True
    ) -> IQResult[Any]:
        """
        Execute the service pipeline.
        
        Args:
            input_data: Initial input data
            context: IQ operation context
            stop_on_error: Whether to stop on first error
            
        Returns:
            Final result from pipeline execution
        """
        if not self._composed_services:
            return IQResult.error_result("No services in pipeline")
        
        current_data = input_data
        pipeline_results = []
        
        for i, service in enumerate(self._composed_services):
            try:
                # Execute service
                result = await service._execute_with_monitoring(current_data, context)
                pipeline_results.append({
                    "service": service.__class__.__name__,
                    "position": i,
                    "result": result
                })
                
                if not result.success:
                    if stop_on_error:
                        return IQResult.error_result(
                            f"Pipeline failed at {service.__class__.__name__}: {result.message}",
                            metadata={
                                "failed_service": service.__class__.__name__,
                                "pipeline_results": pipeline_results
                            }
                        )
                    else:
                        # Continue with next service, but mark as partial
                        continue
                
                # Use result data as input for next service
                current_data = result.data
                
            except Exception as e:
                if stop_on_error:
                    return IQResult.error_result(
                        f"Pipeline error at {service.__class__.__name__}: {str(e)}",
                        metadata={
                            "failed_service": service.__class__.__name__,
                            "pipeline_results": pipeline_results
                        }
                    )
                else:
                    pipeline_results.append({
                        "service": service.__class__.__name__,
                        "position": i,
                        "result": IQResult.error_result(str(e))
                    })
                    continue
        
        # Return final result
        final_result = pipeline_results[-1]["result"] if pipeline_results else IQResult.error_result("No results")
        final_result.metadata = final_result.metadata or {}
        final_result.metadata["pipeline_results"] = pipeline_results
        final_result.metadata["pipeline_services"] = self._service_pipeline
        
        return final_result
    
    async def execute_parallel(
        self, 
        input_data: Any, 
        context: IQContext,
        services: Optional[List[str]] = None
    ) -> Dict[str, IQResult[Any]]:
        """
        Execute services in parallel.
        
        Args:
            input_data: Input data for all services
            context: IQ operation context
            services: List of service names to execute (None for all)
            
        Returns:
            Dictionary mapping service names to results
        """
        import asyncio
        
        services_to_execute = []
        if services:
            for service_name in services:
                service = self.get_service(service_name)
                if service:
                    services_to_execute.append((service_name, service))
        else:
            services_to_execute = [(s.__class__.__name__, s) for s in self._composed_services]
        
        if not services_to_execute:
            return {}
        
        # Execute services in parallel
        tasks = []
        for service_name, service in services_to_execute:
            task = asyncio.create_task(
                service._execute_with_monitoring(input_data, context)
            )
            tasks.append((service_name, task))
        
        # Wait for all tasks to complete
        results = {}
        for service_name, task in tasks:
            try:
                result = await task
                results[service_name] = result
            except Exception as e:
                results[service_name] = IQResult.error_result(str(e))
        
        return results
    
    def get_composition_info(self) -> Dict[str, Any]:
        """
        Get information about the composition.
        
        Returns:
            Dictionary with composition metadata
        """
        return {
            "pipeline": self._service_pipeline,
            "service_count": len(self._composed_services),
            "services": [
                {
                    "name": service.__class__.__name__,
                    "info": service.get_service_info()
                }
                for service in self._composed_services
            ]
        }

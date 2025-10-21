"""
JSON Serializer for Audit Events

Streams audit events to JSON format for exports and reporting.
Memory-efficient implementation using async generators with:
- Structured logging and metrics
- Error recovery (skip bad rows, continue streaming)
- Progress tracking for pagination headers
- Performance monitoring
"""

import json
import time
from typing import AsyncIterator, List, Dict, Any, Optional
from uuid import uuid4

from core_platform.entities.audit.audit_event import AuditEvent
from api_gateway.mappers.audit.audit_event import AuditEventMapper
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class ExportMetrics:
    """Track export performance metrics."""

    def __init__(self, export_id: str):
        self.export_id = export_id
        self.start_time = time.time()
        self.rows_serialized = 0
        self.rows_failed = 0
        self.bytes_written = 0
        self.batches_processed = 0

    def record_row(self, success: bool, bytes_size: int = 0):
        """Record a row serialization attempt."""
        if success:
            self.rows_serialized += 1
            self.bytes_written += bytes_size
        else:
            self.rows_failed += 1

    def record_batch(self):
        """Record a batch processed."""
        self.batches_processed += 1

    def get_summary(self) -> Dict[str, Any]:
        """Get metrics summary."""
        elapsed = time.time() - self.start_time
        return {
            "export_id": self.export_id,
            "duration_seconds": round(elapsed, 2),
            "rows_serialized": self.rows_serialized,
            "rows_failed": self.rows_failed,
            "batches_processed": self.batches_processed,
            "bytes_written": self.bytes_written,
            "rows_per_second": round(self.rows_serialized / elapsed, 2) if elapsed > 0 else 0,
            "mb_per_second": round((self.bytes_written / 1024 / 1024) / elapsed, 2) if elapsed > 0 else 0
        }


class AuditEventJSONSerializer:
    """
    Serializes audit events to JSON format using streaming.

    This serializer is memory-efficient and can handle large exports
    by processing events in batches without loading everything into memory.

    Outputs a JSON array with proper formatting:
    [
      { event1 },
      { event2 },
      ...
    ]

    Example:
        serializer = AuditEventJSONSerializer(user_lookup)
        async for json_chunk in serializer.serialize_stream(event_batches):
            await send_to_client(json_chunk)
    """

    def __init__(
        self,
        user_lookup: Optional[Dict[str, str]] = None,
        export_id: Optional[str] = None,
        enable_error_recovery: bool = True
    ):
        """
        Initialize JSON serializer.

        Args:
            user_lookup: Optional dictionary mapping user IDs to display names
            export_id: Unique export identifier for logging and tracking
            enable_error_recovery: If True, skip bad rows and continue (default: True)
        """
        self.user_lookup = user_lookup or {}
        self.export_id = export_id or str(uuid4())
        self.enable_error_recovery = enable_error_recovery
        self.metrics = ExportMetrics(self.export_id)

    async def serialize_stream(
        self,
        event_batches: AsyncIterator[List[AuditEvent]]
    ) -> AsyncIterator[str]:
        """
        Stream audit events as JSON chunks with error recovery and metrics.

        This method yields JSON data incrementally as a proper JSON array.
        Events are separated by commas and the array is properly opened/closed.
        Bad rows are skipped (if error_recovery enabled) with logging.

        Args:
            event_batches: Async iterator of event batches from repository

        Yields:
            JSON-formatted string chunks

        Example:
            async for batch in repo.stream_entity_events(...):
                events.append(batch)

            async for json_chunk in serializer.serialize_stream(events):
                response_stream.write(json_chunk)
        """
        try:
            logger.info(
                f"🚀 Starting JSON export stream",
                extra={
                    "export_id": self.export_id,
                    "error_recovery": self.enable_error_recovery
                }
            )

            # Start JSON array
            array_start = "[\n"
            yield array_start
            self.metrics.bytes_written += len(array_start.encode('utf-8'))

            first_event = True

            # Process batches as they arrive
            async for batch in event_batches:
                self.metrics.record_batch()

                for event in batch:
                    try:
                        # Transform entity to response format using mapper
                        event_data = AuditEventMapper.to_response(event, self.user_lookup)

                        # Convert to dict if it's a Pydantic model
                        if hasattr(event_data, 'model_dump'):
                            event_data = event_data.model_dump()

                        # Build JSON chunk with proper separators
                        chunk = ""
                        if not first_event:
                            chunk = ",\n"
                        else:
                            first_event = False

                        # Serialize event to JSON
                        event_json = json.dumps(event_data, indent=2, default=str)
                        chunk += event_json
                        chunk_bytes = len(chunk.encode('utf-8'))

                        yield chunk

                        # Record success metrics
                        self.metrics.record_row(success=True, bytes_size=chunk_bytes)

                    except Exception as row_error:
                        # Record failure
                        self.metrics.record_row(success=False)

                        if self.enable_error_recovery:
                            # Log error and continue
                            logger.warning(
                                f"⚠️  Failed to serialize row | export_id={self.export_id} | "
                                f"event_id={getattr(event, 'id', 'unknown')} | "
                                f"error={type(row_error).__name__}: {str(row_error)}",
                                extra={
                                    "export_id": self.export_id,
                                    "event_id": str(getattr(event, 'id', 'unknown')),
                                    "error_type": type(row_error).__name__
                                }
                            )
                            continue
                        else:
                            # Re-raise if error recovery disabled
                            logger.error(
                                f"❌ Row serialization failed | export_id={self.export_id}",
                                exc_info=True
                            )
                            raise

                # Log batch progress every 10 batches
                if self.metrics.batches_processed % 10 == 0:
                    summary = self.metrics.get_summary()
                    logger.info(
                        f"📊 Export progress | export_id={self.export_id} | "
                        f"rows={summary['rows_serialized']} | "
                        f"failed={summary['rows_failed']} | "
                        f"speed={summary['rows_per_second']:.1f} rows/s | "
                        f"batches={summary['batches_processed']}",
                        extra={
                            "export_id": self.export_id,
                            "metrics": summary
                        }
                    )

            # Close JSON array
            array_end = "\n]"
            yield array_end
            self.metrics.bytes_written += len(array_end.encode('utf-8'))

            # Final metrics
            final_metrics = self.metrics.get_summary()
            logger.info(
                f"✅ JSON export completed | export_id={self.export_id} | "
                f"rows={final_metrics['rows_serialized']} | "
                f"failed={final_metrics['rows_failed']} | "
                f"duration={final_metrics['duration_seconds']}s | "
                f"speed={final_metrics['rows_per_second']:.1f} rows/s | "
                f"throughput={final_metrics['mb_per_second']:.2f} MB/s",
                extra={
                    "export_id": self.export_id,
                    "final_metrics": final_metrics
                }
            )

        except Exception as e:
            logger.error(
                f"❌ JSON export stream failed | export_id={self.export_id} | "
                f"error={type(e).__name__}: {str(e)}",
                extra={
                    "export_id": self.export_id,
                    "error_type": type(e).__name__,
                    "metrics": self.metrics.get_summary()
                },
                exc_info=True
            )
            raise

    def get_metrics(self) -> Dict[str, Any]:
        """Get current export metrics."""
        return self.metrics.get_summary()

    def serialize_batch(self, events: List[AuditEvent]) -> str:
        """
        Serialize a batch of events to complete JSON array.

        Useful for smaller exports that fit in memory.

        Args:
            events: List of audit events to serialize

        Returns:
            Complete JSON string as an array
        """
        try:
            logger.info(f"Serializing batch to JSON | count={len(events)}")

            events_data = []
            for event in events:
                event_data = AuditEventMapper.to_response(event, self.user_lookup)

                if hasattr(event_data, 'model_dump'):
                    event_data = event_data.model_dump()

                events_data.append(event_data)

            json_content = json.dumps(events_data, indent=2, default=str)
            logger.info(f"✅ Batch serialized | events={len(events)}")

            return json_content

        except Exception as e:
            logger.error(
                f"❌ Failed to serialize batch to JSON | error={type(e).__name__}",
                exc_info=True
            )
            raise

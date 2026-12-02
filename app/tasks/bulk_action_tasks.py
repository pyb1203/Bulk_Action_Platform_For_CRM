import logging

from app.core.broker import broker

logger = logging.getLogger(__name__)


@broker.task
async def process_bulk_action(bulk_action_id: str) -> None:
    """Placeholder Taskiq task for processing a bulk action (implementation deferred)."""
    logger.info("Triggered process_bulk_action task for bulk_action_id=%s", bulk_action_id)

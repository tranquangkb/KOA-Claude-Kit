# Inventory business rules

- Stock can never go below zero; an order that would do so is rejected.
- When stock of an item falls below its reorder level, the system creates a reorder request.
- Only warehouse managers may adjust stock by hand, and every adjustment needs a reason.

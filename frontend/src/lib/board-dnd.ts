import type { Task } from "@/services/types";

/**
 * What a card dropped on a column should do: move it there, or nothing.
 *
 * Nothing when the card is already in that column - e.g. a drag that was
 * let go over the card's own column. `/move` without a position means
 * "append to the end", so sending it anyway would silently push the card
 * to the bottom of its own column (and refetch the board for no reason).
 * Also nothing for a task id that isn't on this board.
 */
export function dropTarget(
  tasks: Pick<Task, "id" | "columnId">[],
  taskId: string,
  columnId: string,
): { taskId: string; columnId: string } | null {
  const task = tasks.find((t) => t.id === taskId);
  if (!task || task.columnId === columnId) return null;
  return { taskId, columnId };
}

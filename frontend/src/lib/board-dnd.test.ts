import { describe, expect, it } from "vitest";

import { dropTarget } from "./board-dnd";

const tasks = [
  { id: "t1", columnId: "todo" },
  { id: "t2", columnId: "doing" },
];

describe("dropTarget", () => {
  it("moves a card dropped on a different column", () => {
    expect(dropTarget(tasks, "t1", "doing")).toEqual({ taskId: "t1", columnId: "doing" });
  });

  it("does nothing when a card is dropped back on its own column", () => {
    expect(dropTarget(tasks, "t1", "todo")).toBeNull();
  });

  it("does nothing for a task that isn't on this board", () => {
    expect(dropTarget(tasks, "elsewhere", "doing")).toBeNull();
  });
});

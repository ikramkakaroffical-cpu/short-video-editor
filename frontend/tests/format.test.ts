import { describe, expect, it } from "vitest";
import { localTimeStamp } from "@/lib/api";
import { formatDuration, formatSize } from "@/lib/format";

describe("friendly formats", () => {
  it("shows lengths as minutes:seconds", () => {
    expect(formatDuration(0)).toBe("0:00");
    expect(formatDuration(12.4)).toBe("0:12");
    expect(formatDuration(90)).toBe("1:30");
  });

  it("shows sizes without needless decimals", () => {
    expect(formatSize(900)).toBe("900 B");
    expect(formatSize(2_400_000)).toBe("2.3 MB");
    expect(formatSize(500 * 1024 * 1024)).toBe("500 MB");
  });

  it("makes a date-time label for the video name from the user's clock", () => {
    expect(localTimeStamp(new Date(2026, 11, 6, 9, 5, 3))).toBe("20261206-090503");
  });
});

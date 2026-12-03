import { describe, expect, it } from "vitest";
import { formatMoney, subtractMoney, localDate } from "../services/format";

describe("Exact financial display and local operation date", () => {
  it("retains paise for values that cannot safely be multiplied by 100 as a float", () => {
    expect(subtractMoney("99999999999999.99", "99999999999999.98")).toBe("0.01");
    expect(formatMoney("99999999999999.99")).toContain(".99");
  });
  it("retains negative adjustments", () => {
    expect(subtractMoney("100.00", "100.01")).toBe("-0.01");
    expect(formatMoney("-1250.25")).toBe("-1,250.25");
  });
  it("uses the browser's local calendar date", () => {
    expect(localDate(new Date(2026, 0, 2, 0, 1))).toBe("2026-01-02");
  });
});

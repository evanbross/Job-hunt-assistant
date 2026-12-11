/*!
 * Copyright (c) 2026 ZombieTech LLC. All rights reserved.
 *
 * SPDX-License-Identifier: PolyForm-Strict-1.0.0
 * See LICENSE in the project root for the full terms.
 *
 * Licensing inquiries: license@zombietech.biz
 */

// ai: claude-opus-5-5 | 2026-12-08
// jobFoundDateLabel(): the local date a job was found, from found_at. Expected
// values come from the same instant's local calendar fields, so these hold in
// any timezone the suite runs in.
import { afterEach, describe, expect, it, vi } from "vitest";
import { formatJobFoundDate, jobFoundDateLabel } from "./dateTimeUtils.ts";

function localDate(instant: string): string {
  const d = new Date(instant);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

describe("jobFoundDateLabel", () => {
  it("shows the local date of a timed found_at", () => {
    // Lockheed Martin capture: 2026-12-09 01:20 UTC is the evening of Dec 8 in the US.
    expect(jobFoundDateLabel({ found_at: "2026-12-09T01:20:10+00:00" })).toBe(localDate("2026-12-09T01:20:10Z"));
  });

  it("keeps a date-only job's date: noon UTC reads as that date across the Americas and Europe", () => {
    const label = jobFoundDateLabel({ found_at: "2026-11-14T12:00:00+00:00" });

    expect(label).toBe(localDate("2026-11-14T12:00:00Z"));
    if (Math.abs(new Date("2026-11-14T12:00:00Z").getTimezoneOffset()) < 12 * 60) {
      expect(label).toBe("2026-11-14");
    }
  });

  it("returns an empty string when there is no found_at", () => {
    expect(jobFoundDateLabel({ found_at: null })).toBe("");
    expect(jobFoundDateLabel({})).toBe("");
  });
});

// ai: claude-opus-5-5 | 2026-12-11
// Review finding #6: the viewer's timezone must never move a date-only job's
// date. vi.stubEnv sets process.env.TZ, which Node re-reads on assignment, so
// each case runs in a real zone at the edge of the offset range.
describe("jobFoundDateLabel across timezones", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  const dateOnlyDec9 = { found_at: "2026-12-09T12:00:00+00:00", found_at_has_time: false };

  it.each([
    ["Pacific/Auckland", "UTC+13 in December"],
    ["Pacific/Kiritimati", "UTC+14"],
    ["Etc/GMT+12", "UTC-12"],
  ])("keeps a date-only job on its stored date in %s (%s)", (zone) => {
    vi.stubEnv("TZ", zone);
    expect(jobFoundDateLabel(dateOnlyDec9)).toBe("2026-12-09");
    expect(formatJobFoundDate(dateOnlyDec9)).toBe(new Date(2026, 11, 9).toLocaleDateString());
  });

  it("still shows a timed found_at on the viewer's local date", () => {
    vi.stubEnv("TZ", "Pacific/Auckland");
    const timed = { found_at: "2026-12-09T12:00:00+00:00", found_at_has_time: true };
    expect(jobFoundDateLabel(timed)).toBe("2026-12-10"); // 01:00 on Dec 10 in Auckland
    expect(jobFoundDateLabel({ found_at: timed.found_at })).toBe("2026-12-10"); // no flag: a timestamp
  });

  it("formats nothing when there is no found_at", () => {
    expect(formatJobFoundDate({ found_at: null, found_at_has_time: false })).toBe("");
  });
});

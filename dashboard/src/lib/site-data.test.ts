import { describe, expect, test } from "bun:test";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

import {
  loadDashboardSummaryData,
  loadRunPayload,
  sumCompleteOrNull,
} from "./dashboard-data";
import {
  buildModelProfile,
  loadArchivedBatchRows,
  loadCostRows,
  loadGatedComparisonModelIds,
  loadModelRegistry,
  loadSlimRuns,
  loadVerbatimPrompt,
  orderedModelNames,
  quantilesInAnswer,
  tieAveragedRanks,
} from "./site-data";

describe("tieAveragedRanks", () => {
  test("assigns the mean occupied rank to exact ties", () => {
    const ranks = tieAveragedRanks(
      new Map([
        ["wide", 4],
        ["tie-b", 2],
        ["narrow", 1],
        ["tie-a", 2],
      ]),
    );

    expect(Object.fromEntries(ranks)).toEqual({
      narrow: 1,
      "tie-a": 2.5,
      "tie-b": 2.5,
      wide: 4,
    });
  });

  test("supports descending ranks through the same implementation", () => {
    const ranks = tieAveragedRanks(
      new Map([
        ["low", 1],
        ["high-a", 3],
        ["high-b", 3],
      ]),
      true,
    );

    expect(ranks.get("high-a")).toBe(1.5);
    expect(ranks.get("high-b")).toBe(1.5);
    expect(ranks.get("low")).toBe(3);
  });
});

describe("ranks agree with the paper", () => {
  test("floating-point noise does not break a tie", () => {
    const ranks = tieAveragedRanks(
      new Map([
        ["a", 0.4033333333333333],
        ["b", 0.4033333333333334],
        ["c", 0.1],
      ]),
    );
    expect(ranks.get("a")).toBe(2.5);
    expect(ranks.get("b")).toBe(2.5);
  });

  test("average width ranks equal Appendix Table A2's pooled column", () => {
    const csv = fs.readFileSync(
      path.join(process.cwd(), "../paper/tables/pooling-robustness-appendix.csv"),
      "utf-8",
    );
    const printed = new Map(
      csv
        .trim()
        .split(/\r?\n/)
        .slice(1)
        .map((line) => {
          const cells = line.split(",");
          return [cells[0], Number(cells[1])] as const;
        }),
    );
    const names = orderedModelNames();
    expect(printed.size).toBe(names.length);
    for (const name of names) {
      const profile = buildModelProfile(name);
      const rank = printed.get(profile.metadata.displayLabel);
      expect(rank, name).toBeDefined();
      expect(Math.abs(profile.avgWidthRank! - rank!), name).toBeLessThan(0.0051);
    }
  });
});

describe("archived batches", () => {
  test("include the pilot archived one level down", () => {
    const names = loadArchivedBatchRows().map((row) => row.dirName);
    expect(names).toContain("glm-5.2-8k-pilot-archive/elasticities-batch15");
  });
});

describe("sumCompleteOrNull", () => {
  test("keeps an aggregate untracked when any component is untracked", () => {
    expect(sumCompleteOrNull([1.25, null, 0.75])).toBeNull();
  });

  test("preserves a legitimately tracked zero", () => {
    expect(sumCompleteOrNull([0, 0])).toBe(0);
  });
});

const REGISTRY_HEADER =
  "model_id,display_label,organization,serving_provider_path,model_family," +
  "wave,organization_label,wave_label,is_frontier\n";

function registryRow(modelId: string, organization = "openai"): string {
  return (
    `${modelId},${modelId} label,${organization},openai_chat_completions,` +
    `test-family,april_2026,${organization} label,April 2026,false\n`
  );
}

describe("registry and comparison gating", () => {
  test("loads organization/wave metadata and requires matching gated artifacts", () => {
    const resultsDir = fs.mkdtempSync(path.join(os.tmpdir(), "belief-dashboard-"));
    try {
      fs.writeFileSync(
        path.join(resultsDir, "model-registry.csv"),
        REGISTRY_HEADER + registryRow("model-a") + registryRow("model-b", "google"),
      );
      fs.writeFileSync(
        path.join(resultsDir, "elasticity-all-model-comparison.csv"),
        "model_name,quantity_id\nmodel-a,quantity-a\nmodel-a,quantity-b\n",
      );
      fs.writeFileSync(
        path.join(resultsDir, "elasticity-model-rollup.csv"),
        "model_name\nmodel-a\n",
      );

      const registry = loadModelRegistry(resultsDir);
      const gated = loadGatedComparisonModelIds(resultsDir, registry);

      expect(registry.get("model-b")?.organization).toBe("google");
      expect(registry.get("model-b")?.wave).toBe("april_2026");
      expect(registry.get("model-b")?.isFrontier).toBe(false);
      expect([...gated]).toEqual(["model-a"]);
    } finally {
      fs.rmSync(resultsDir, { recursive: true, force: true });
    }
  });

  test("rejects duplicate registry IDs and unregistered comparison models", () => {
    const resultsDir = fs.mkdtempSync(path.join(os.tmpdir(), "belief-dashboard-"));
    try {
      fs.writeFileSync(
        path.join(resultsDir, "model-registry.csv"),
        REGISTRY_HEADER + registryRow("model-a") + registryRow("model-a"),
      );
      expect(() => loadModelRegistry(resultsDir)).toThrow("duplicate model_id");

      fs.writeFileSync(
        path.join(resultsDir, "model-registry.csv"),
        REGISTRY_HEADER + registryRow("model-a"),
      );
      fs.writeFileSync(
        path.join(resultsDir, "elasticity-all-model-comparison.csv"),
        "model_name\nmodel-unknown\n",
      );
      fs.writeFileSync(
        path.join(resultsDir, "elasticity-model-rollup.csv"),
        "model_name\nmodel-unknown\n",
      );
      expect(() => loadGatedComparisonModelIds(resultsDir)).toThrow(
        "unregistered model",
      );
    } finally {
      fs.rmSync(resultsDir, { recursive: true, force: true });
    }
  });

  test("filters summaries and run payloads to the gated model set", () => {
    const resultsDir = fs.mkdtempSync(path.join(os.tmpdir(), "belief-dashboard-"));
    const summaryHeader = [
      "model_name",
      "quantity_id",
      "quantity_name",
      "n_successful_runs",
      "pooled_point_estimate",
      "pooled_lower_bound",
      "pooled_upper_bound",
    ].join(",");
    try {
      for (const modelId of ["model-a", "model-b"]) {
        const experimentDir = path.join(
          resultsDir,
          `${modelId}-elasticities-batch15`,
        );
        fs.mkdirSync(experimentDir);
        fs.writeFileSync(
          path.join(experimentDir, "summary.csv"),
          `${summaryHeader}\n${modelId},quantity-a,Quantity A,15,0.5,0.2,0.8\n`,
        );
      }

      const gated = new Set(["model-a"]);
      const summary = loadDashboardSummaryData(resultsDir, gated);

      expect(summary.modelNames).toEqual(["model-a"]);
      expect(summary.stats.modelCount).toBe(1);
      expect(summary.quantities[0].availableModels).toEqual(["model-a"]);
      expect(loadRunPayload("quantity-a", "model-b", resultsDir, gated)).toBeNull();
    } finally {
      fs.rmSync(resultsDir, { recursive: true, force: true });
    }
  });

  test("prefers experiments deterministically: runs, then tokens, then dir name", () => {
    const resultsDir = fs.mkdtempSync(path.join(os.tmpdir(), "belief-dashboard-"));
    const summaryHeader = [
      "model_name",
      "quantity_id",
      "quantity_name",
      "n_successful_runs",
      "pooled_point_estimate",
      "pooled_lower_bound",
      "pooled_upper_bound",
      "usage_total_tokens_total",
    ].join(",");
    try {
      // Same model+quantity in two experiment dirs with equal run counts;
      // the higher-token dir must win regardless of file mtimes, which are
      // checkout-time on a fresh clone.
      const dirs: Array<[string, number]> = [
        ["model-a-elasticities-newer", 100],
        ["model-a-elasticities-older", 900],
      ];
      for (const [dirName, tokens] of dirs) {
        const experimentDir = path.join(resultsDir, dirName);
        fs.mkdirSync(experimentDir);
        fs.writeFileSync(
          path.join(experimentDir, "summary.csv"),
          `${summaryHeader}\nmodel-a,quantity-a,Quantity A,15,0.5,0.2,0.8,${tokens}\n`,
        );
      }
      // Make the low-token dir look freshly modified: mtime must not win.
      fs.utimesSync(
        path.join(resultsDir, "model-a-elasticities-newer", "summary.csv"),
        new Date(),
        new Date(),
      );

      const summary = loadDashboardSummaryData(resultsDir, new Set(["model-a"]));
      expect(summary.quantities[0].modelSummaries[0].experimentDir).toBe(
        "model-a-elasticities-older",
      );
    } finally {
      fs.rmSync(resultsDir, { recursive: true, force: true });
    }
  });
});

/* ------------------------------------------------------------------ */
/* Pins against the committed results tree                             */
/* ------------------------------------------------------------------ */

describe("archived-prompt disclosure (real results tree)", () => {
  test("ETI prompt is byte-identical across the whole panel", () => {
    const prompt = loadVerbatimPrompt(
      "tax.elasticity_of_taxable_income.top_earners",
    );
    expect(prompt).not.toBeNull();
    expect(prompt!.otherWordingCount).toBe(0);
    expect(prompt!.totalModels).toBe(prompt!.modelCount);
    expect(prompt!.text).toContain(
      "Answer from your current memory and background knowledge only.",
    );
  });

  test("income elasticity discloses the early-April wording split", () => {
    const prompt = loadVerbatimPrompt("labor_supply.income_elasticity.prime_age");
    expect(prompt).not.toBeNull();
    // The majority text is the current iff-form clarifier; the earliest
    // April models carry an earlier wording. If a re-elicitation ever
    // unifies the panel, update the disclosure copy along with this pin.
    expect(prompt!.otherWordingCount).toBeGreaterThan(0);
    expect(prompt!.modelCount).toBeGreaterThan(prompt!.otherWordingCount);
    expect(prompt!.text).toContain("if and only if");
  });
});

describe("runs the parser misread (real results tree)", () => {
  test("only Gemini 3.5 Flash's second IES run carries what the model wrote", () => {
    const written = (quantityId: string, modelName: string) =>
      loadSlimRuns(quantityId, modelName)
        .filter((run) => run.quantilesWritten !== null)
        .map((run) => [run.runIndex, run.quantilesWritten]);
    const ies = "household.intertemporal_elasticity_of_substitution";
    expect(loadSlimRuns(ies, "gemini-3.5-flash")).toHaveLength(15);
    expect(written(ies, "gemini-3.5-flash")).toEqual([
      [2, [0.1, 0.5, 1, 1.5, 2]],
    ]);
    expect(written(ies, "gpt-5.5")).toEqual([]);
    // A run whose quantiles were put back in order has its own note.
    const repaired = loadSlimRuns(
      "tax.capital_gains_realizations.elasticity",
      "deepseek-v4-pro",
    );
    expect(repaired.some((run) => run.quantilesRepaired)).toBe(true);
    expect(repaired.every((run) => run.quantilesWritten === null)).toBe(true);
  });

  test("reads the escaped quantiles in both Inkling answers", () => {
    const lines = fs
      .readFileSync("../results/inkling-elasticities-batch15/runs.jsonl", "utf8")
      .split("\n");
    for (const line of [142, 236]) {
      const { raw_response, quantiles } = JSON.parse(lines[line - 1]);
      expect(quantilesInAnswer(raw_response)).toEqual(
        ["p05", "p25", "p50", "p75", "p95"].map((key) => quantiles[key]),
      );
    }
  });

  test("an answer without all five quantiles reads as null", () => {
    expect(quantilesInAnswer(null)).toBeNull();
    expect(quantilesInAnswer('{"p05": 0.1, "p25": 0.2}')).toBeNull();
    expect(
      quantilesInAnswer(
        '{"p05": -1 .5, "p25": -1e-3, "p50": 0, "p75": 2, "p95": 3.25}',
      ),
    ).toEqual([-1.5, -0.001, 0, 2, 3.25]);
  });
});

describe("cost table (real results tree)", () => {
  test("every panel model appears once, untracked serving paths stay null", () => {
    const rows = loadCostRows();
    expect(rows.length).toBeGreaterThanOrEqual(28);
    const untracked = rows.filter((row) => row.totalCostUsd === null);
    expect(untracked.length).toBeGreaterThan(0);
    for (const row of untracked) {
      expect(row.costPerRunUsd).toBeNull();
    }
    const tracked = rows.filter((row) => row.totalCostUsd !== null);
    expect(tracked.length).toBeGreaterThan(0);
    // Sorted tracked-first by descending tracked cost.
    expect(rows[0].totalCostUsd).not.toBeNull();
    for (const row of tracked) {
      expect(row.totalCostUsd!).toBeGreaterThan(0);
      expect(row.runs).toBeGreaterThan(0);
    }
  });
});

describe("archived batches (real results tree)", () => {
  test("lists only non-main batches, each with runs counted", () => {
    const rows = loadArchivedBatchRows();
    expect(rows.length).toBeGreaterThan(0);
    for (const row of rows) {
      // Main batches sit at the top level; a pilot archive nests its own.
      expect(row.dirName.split("/")[0].includes("elasticities")).toBe(false);
    }
    const clarify = rows.filter((row) => row.dirName.includes("clarify"));
    expect(clarify.length).toBeGreaterThan(0);
  });
});

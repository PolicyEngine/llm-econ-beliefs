import { expect, test } from "bun:test";
import { renderToStaticMarkup } from "react-dom/server";

import { FilteredStripPlot } from "./filtered-strip-plot";

const row = { modelName: "deepseek-v4-pro", center: 30.1, lower: 1.2, upper: 65.9, width: 64.7 };
const meta = {
  "deepseek-v4-pro": { organization: "deepseek", organizationLabel: "DeepSeek", isFrontier: true },
};

test("a width of percentages is in percentage points", () => {
  const percent = renderToStaticMarkup(<FilteredStripPlot rows={[row]} meta={meta} percent />);
  expect(percent).toContain("90% [1.2%, 65.9%]");
  expect(percent).toContain("width 64.7 percentage points");
  expect(percent).not.toContain("64.7%");
});

test("other widths use the value format", () => {
  const plain = renderToStaticMarkup(<FilteredStripPlot rows={[row]} meta={meta} />);
  expect(plain).toContain("width 64.7");
  expect(plain).not.toContain("percentage points");
});

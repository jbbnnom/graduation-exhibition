import fs from "node:fs/promises";
import path from "node:path";
import { SpreadsheetFile, Workbook } from "@oai/artifact-tool";

const root = globalThis.nodeRepl?.cwd ?? process.cwd();
const metricsDir = path.join(root, "outputs", "metrics");
const outputDir = path.join(root, "outputs", "reports");
const outputPath = path.join(outputDir, "scenario_1_to_6_control_results.xlsx");

const scenarios = [
  { id: 1, name: "Scenario 1", key: "scenario_1_random_arrivals", group: "Demand pattern", condition: "Congested", pattern: "Random arrivals" },
  { id: 2, name: "Scenario 2", key: "scenario_2_platooned_mainline", group: "Demand pattern", condition: "Congested", pattern: "Platooned mainline" },
  { id: 3, name: "Scenario 3", key: "scenario_3_demand_swap", group: "Demand pattern", condition: "Congested", pattern: "Demand swap" },
  { id: 4, name: "Scenario 4", key: "scenario_4_traffic_congested", group: "Traffic level", condition: "Congested", pattern: "Traffic level: congested" },
  { id: 5, name: "Scenario 5", key: "scenario_5_traffic_moderate", group: "Traffic level", condition: "Moderate", pattern: "Traffic level: moderate" },
  { id: 6, name: "Scenario 6", key: "scenario_6_traffic_light", group: "Traffic level", condition: "Light", pattern: "Traffic level: light" },
];

const methods = [
  { label: "Fixed-time", suffix: "fixed_time", runs: "5-run seeded avg" },
  { label: "Full-actuated", suffix: "full_actuated", runs: "5-run seeded avg" },
  { label: "Tabular Q", suffix: "tabular_q_500", runs: "500 train / 5-run seeded eval" },
  { label: "Tuned DQN", suffix: "dqn_500_tuned", runs: "500 train / 5-run seeded eval" },
];

const detailMetrics = [
  ["Avg delay (s)", "avg_delay_seconds"],
  ["Avg queue (m)", "avg_queue_length_m"],
  ["Avg waiting (s)", "avg_waiting_time_seconds"],
  ["Throughput (veh)", "throughput_vehicles"],
  ["Completed (veh)", "completed_vehicles"],
  ["Avg travel time (s)", "avg_travel_time_seconds"],
  ["P95 queue (m)", "p95_queue_length_m"],
  ["Switch count", "switch_count"],
  ["LOS", "intersection_los"],
];

function asNumber(value) {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function pctLowerIsBetter(base, target) {
  const b = asNumber(base);
  const t = asNumber(target);
  if (!b || t === null) return "";
  return (b - t) / b;
}

function pctHigherIsBetter(base, target) {
  const b = asNumber(base);
  const t = asNumber(target);
  if (!b || t === null) return "";
  return (t - b) / b;
}

function round(value, digits = 3) {
  return typeof value === "number" ? Number(value.toFixed(digits)) : value;
}

async function readJson(filePath) {
  return JSON.parse(await fs.readFile(filePath, "utf8"));
}

function writeBlock(sheet, address, rows) {
  sheet.getRange(address).getResizedRange(rows.length - 1, rows[0].length - 1).values = rows;
}

function styleTitle(range) {
  range.format.font.bold = true;
  range.format.font.size = 16;
  range.format.font.color = "#111827";
}

function styleHeader(range) {
  range.format.font.bold = true;
  range.format.font.color = "#FFFFFF";
  range.format.fill.color = "#2563EB";
  range.format.horizontalAlignment = "Center";
  range.format.verticalAlignment = "Center";
  range.format.wrapText = true;
}

function styleSubHeader(range) {
  range.format.font.bold = true;
  range.format.fill.color = "#DBEAFE";
  range.format.font.color = "#1E3A8A";
}

function setWidths(sheet, widths) {
  widths.forEach((width, idx) => {
    sheet.getRangeByIndexes(0, idx, 1, 1).format.columnWidthPx = width;
  });
}

const rows = [];
const sources = [];

for (const scenario of scenarios) {
  for (const method of methods) {
    const sourceFile = `${scenario.key}_${method.suffix}_eval_current.json`;
    const sourcePath = path.join(metricsDir, sourceFile);
    const data = await readJson(sourcePath);
    rows.push({
      ...scenario,
      method: method.label,
      runNote: method.runs,
      sourceFile,
      avgDelay: data.avg_delay_seconds,
      avgQueue: data.avg_queue_length_m,
      avgWaiting: data.avg_waiting_time_seconds,
      throughput: data.throughput_vehicles,
      completed: data.completed_vehicles,
      travelTime: data.avg_travel_time_seconds,
      p95Queue: data.p95_queue_length_m,
      switches: data.switch_count,
      los: data.intersection_los,
      green0: data.phase_green_seconds?.["0"] ?? data.phase_green_seconds?.[0] ?? "",
      green1: data.phase_green_seconds?.["1"] ?? data.phase_green_seconds?.[1] ?? "",
      green2: data.phase_green_seconds?.["2"] ?? data.phase_green_seconds?.[2] ?? "",
      green3: data.phase_green_seconds?.["3"] ?? data.phase_green_seconds?.[3] ?? "",
    });
    sources.push([scenario.name, method.label, sourceFile, method.runs]);
  }
}

const workbook = Workbook.create();
const summary = workbook.worksheets.add("Summary");
const detail = workbook.worksheets.add("Scenario Detail");
const dqn = workbook.worksheets.add("DQN Comparison");
const source = workbook.worksheets.add("Source Files");

summary.showGridLines = false;
detail.showGridLines = false;
dqn.showGridLines = false;
source.showGridLines = false;

writeBlock(summary, "A1", [["Traffic Signal Control Results - Scenarios 1 to 6"]]);
styleTitle(summary.getRange("A1"));
writeBlock(summary, "A3", [[
  "Scenario",
  "Scenario group",
  "Condition",
  "Pattern",
  "Best delay method",
  "Best delay (s)",
  "Best throughput method",
  "Best throughput (veh)",
  "DQN vs Tabular delay",
  "DQN vs Full delay gap",
]]);
styleHeader(summary.getRange("A3:J3"));

const summaryRows = scenarios.map((scenario) => {
  const scenarioRows = rows.filter((row) => row.id === scenario.id);
  const bestDelay = [...scenarioRows].sort((a, b) => a.avgDelay - b.avgDelay)[0];
  const bestThroughput = [...scenarioRows].sort((a, b) => b.throughput - a.throughput)[0];
  const tabular = scenarioRows.find((row) => row.method === "Tabular Q");
  const tuned = scenarioRows.find((row) => row.method === "Tuned DQN");
  const full = scenarioRows.find((row) => row.method === "Full-actuated");
  return [
    scenario.name,
    scenario.group,
    scenario.condition,
    scenario.pattern,
    bestDelay.method,
    round(bestDelay.avgDelay),
    bestThroughput.method,
    round(bestThroughput.throughput),
    pctLowerIsBetter(tabular.avgDelay, tuned.avgDelay),
    pctLowerIsBetter(full.avgDelay, tuned.avgDelay),
  ];
});
writeBlock(summary, "A4", summaryRows);
summary.getRange("I4:J9").setNumberFormat("0.0%");
summary.getRange("F4:H9").setNumberFormat("0.000");
setWidths(summary, [95, 120, 95, 165, 125, 105, 145, 130, 125, 125]);
summary.freezePanes.freezeRows(3);

const summaryChart = summary.charts.add("ColumnClustered", {
  title: "Average Delay by Scenario",
  categories: scenarios.map((s) => `S${s.id}`),
  series: methods.map((method) => ({
    name: method.label,
    values: scenarios.map((scenario) => rows.find((row) => row.id === scenario.id && row.method === method.label).avgDelay),
  })),
  hasLegend: true,
  legend: { position: "bottom" },
  from: { row: 11, col: 1 },
  extent: { widthPx: 780, heightPx: 330 },
});
summaryChart.valueAxisTitle = "Avg delay (seconds)";

writeBlock(detail, "A1", [["Scenario-by-Scenario Detailed Metrics"]]);
styleTitle(detail.getRange("A1"));
const detailHeader = [
  "Scenario",
  "Group",
  "Condition",
  "Pattern",
  "Method",
  "Run note",
  ...detailMetrics.map(([label]) => label),
  "Green P0 (s)",
  "Green P1 (s)",
  "Green P2 (s)",
  "Green P3 (s)",
];
writeBlock(detail, "A3", [detailHeader]);
styleHeader(detail.getRange("A3:R3"));
const detailRows = rows.map((row) => [
  row.name,
  row.group,
  row.condition,
  row.pattern,
  row.method,
  row.runNote,
  round(row.avgDelay),
  round(row.avgQueue),
  round(row.avgWaiting),
  round(row.throughput),
  round(row.completed),
  round(row.travelTime),
  round(row.p95Queue),
  round(row.switches),
  row.los,
  round(row.green0),
  round(row.green1),
  round(row.green2),
  round(row.green3),
]);
writeBlock(detail, "A4", detailRows);
detail.getRange("G4:N27").setNumberFormat("0.000");
detail.getRange("P4:S27").setNumberFormat("0.000");
setWidths(detail, [95, 115, 90, 155, 105, 150, 105, 105, 110, 115, 115, 120, 105, 90, 65, 90, 90, 90, 90]);
detail.freezePanes.freezeRows(3);

writeBlock(dqn, "A1", [["Tuned DQN Relative Comparison"]]);
styleTitle(dqn.getRange("A1"));
writeBlock(dqn, "A3", [[
  "Scenario",
  "Condition",
  "DQN delay vs Tabular",
  "DQN queue vs Tabular",
  "DQN throughput vs Tabular",
  "DQN delay vs Fixed",
  "DQN delay vs Full",
  "DQN throughput vs Full",
  "Interpretation",
]]);
styleHeader(dqn.getRange("A3:I3"));
const dqnRows = scenarios.map((scenario) => {
  const scenarioRows = rows.filter((row) => row.id === scenario.id);
  const fixed = scenarioRows.find((row) => row.method === "Fixed-time");
  const full = scenarioRows.find((row) => row.method === "Full-actuated");
  const tabular = scenarioRows.find((row) => row.method === "Tabular Q");
  const tuned = scenarioRows.find((row) => row.method === "Tuned DQN");
  const tabDelay = pctLowerIsBetter(tabular.avgDelay, tuned.avgDelay);
  const fixedGap = pctLowerIsBetter(fixed.avgDelay, tuned.avgDelay);
  const fullGap = pctLowerIsBetter(full.avgDelay, tuned.avgDelay);
  const interpretation =
    fullGap >= 0
      ? "DQN beats or matches full-actuated on delay"
      : fixedGap >= 0
        ? "DQN beats fixed-time but trails full-actuated"
        : "DQN improves over tabular but trails conventional controls";
  return [
    scenario.name,
    scenario.condition,
    tabDelay,
    pctLowerIsBetter(tabular.avgQueue, tuned.avgQueue),
    pctHigherIsBetter(tabular.throughput, tuned.throughput),
    fixedGap,
    fullGap,
    pctHigherIsBetter(full.throughput, tuned.throughput),
    interpretation,
  ];
});
writeBlock(dqn, "A4", dqnRows);
dqn.getRange("C4:H9").setNumberFormat("0.0%");
setWidths(dqn, [95, 90, 125, 125, 145, 120, 120, 145, 285]);
dqn.freezePanes.freezeRows(3);

writeBlock(source, "A1", [["Source Result Files"]]);
styleTitle(source.getRange("A1"));
writeBlock(source, "A3", [["Scenario", "Method", "Metrics JSON", "Run note"]]);
styleHeader(source.getRange("A3:D3"));
writeBlock(source, "A4", sources);
writeBlock(source, "A30", [["Notes"]]);
styleSubHeader(source.getRange("A30"));
writeBlock(source, "A31", [
  ["All policies are evaluated on the shared SUMO seed set 12001-12005."],
  ["Full-actuated is evaluated seed-by-seed and aggregated because the shared evaluator CLI does not directly support --runs for that policy."],
  ["Tabular Q and Tuned DQN were trained for 500 episodes per scenario; evaluation seeds are separate from training."],
]);
setWidths(source, [95, 105, 430, 165]);
source.freezePanes.freezeRows(3);

for (const ws of [summary, detail, dqn, source]) {
  const used = ws.getUsedRange();
  used.format.verticalAlignment = "Center";
  used.format.wrapText = true;
}

await fs.mkdir(outputDir, { recursive: true });
const rendered = await workbook.render({ sheetName: "Summary", range: "A1:J25", scale: 1 });
if (!rendered) {
  throw new Error("Summary sheet render failed.");
}
const formulaErrors = await workbook.inspect({
  kind: "match",
  searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A",
  options: { useRegex: true, maxResults: 50 },
  summary: "formula error scan",
});
if (formulaErrors.ndjson.includes("\"kind\":\"match\"")) {
  throw new Error(`Formula error found: ${formulaErrors.ndjson}`);
}

const output = await SpreadsheetFile.exportXlsx(workbook);
await output.save(outputPath);

console.log(outputPath);

import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { CanvasBlock } from "../types";
import { BLOCK_CARD, VISUAL_BREAKOUT_WIDE } from "./containers";
import { optionalString, records } from "./payload";
import { BlockTitle } from "./typography";

type ChartBlockProps = {
  block: CanvasBlock;
};

type Series = {
  label: string;
  points: Point[];
};

type Point = {
  x: number;
  y: number;
};

const LINE_SERIES_CLASSES = [
  "stroke-brand [&_.recharts-line-curve]:stroke-brand",
  "stroke-info [&_.recharts-line-curve]:stroke-info",
  "stroke-correct [&_.recharts-line-curve]:stroke-correct",
  "stroke-warning [&_.recharts-line-curve]:stroke-warning",
];
const STROKE_CLASSES = ["stroke-brand", "stroke-info", "stroke-correct", "stroke-warning"];
const SERIES_FILL_CLASSES = [
  "fill-brand",
  "fill-info",
  "fill-correct",
  "fill-warning",
];
const SERIES_SWATCH_CLASSES = ["bg-brand", "bg-info", "bg-correct", "bg-warning"];
const AXIS_COLOR = "var(--fg-muted)";
const GRID_COLOR = "var(--edge-faint)";
const MAX_X_AXIS_TICKS = 8;
// Recharts DefaultTooltipContent uses entry.color (Line stroke defaults to #3182bd) and
// falls back to #000. itemStyle wins, so chrome has to be stated here -- CSS on the mark
// never reaches the tooltip item.
const TOOLTIP_CONTENT_STYLE = {
  background: "var(--surface-2)",
  border: "1px solid var(--edge)",
  color: "var(--fg)",
};
const TOOLTIP_ITEM_STYLE = { color: "var(--fg)" };
// Recharts draws an axis title inside the axis band, so a labelled axis needs a band to hold it.
const LABELLED_X_AXIS_HEIGHT = 46;
const LABELLED_Y_AXIS_WIDTH = 76;

export function ChartBlock({ block }: ChartBlockProps) {
  const title = optionalString(block.payload, "title");
  const chartType = optionalString(block.payload, "chart_type") ?? "line";
  const xLabel = optionalString(block.payload, "x_label");
  const yLabel = optionalString(block.payload, "y_label");
  const series = chartSeries(block.payload.series);

  return (
    <section>
      <BlockTitle className="mb-3">{title}</BlockTitle>
      {series.length < 2 ? null : <ChartLegend series={series} />}
      <div className={`${VISUAL_BREAKOUT_WIDE} ${BLOCK_CARD}`}>
        <div className="h-72 min-w-0" role="img" aria-label={title ?? "Chart"}>
          {chartType === "scatter" ? (
            <ScatterSeries series={series} xLabel={xLabel} yLabel={yLabel} />
          ) : (
            <CartesianSeries
              chartType={chartType}
              series={series}
              xLabel={xLabel}
              yLabel={yLabel}
            />
          )}
        </div>
        <ChartDataTable series={series} title={title} xLabel={xLabel} />
      </div>
    </section>
  );
}

// Which line is which was answerable only by hovering it, so a two-line teaching chart could not be
// read at all. One series needs no key: the title and the axes already name what is plotted.
function ChartLegend({ series }: { series: Series[] }) {
  return (
    <ul
      aria-label="Chart series"
      className="mb-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-fg-muted"
    >
      {series.map((entry, index) => (
        <li className="flex min-w-0 items-center gap-1.5" key={entry.label}>
          <span aria-hidden="true" className={`size-2 shrink-0 rounded-full ${swatchClass(index)}`} />
          <span className="truncate">{entry.label}</span>
        </li>
      ))}
    </ul>
  );
}

// The payload carries every plotted point, so the chart has a reading that does not depend on
// seeing it: role="img" gave a screen reader the title and nothing else. It stays out of the layout
// and out of the tab order -- the numbers are already on screen for anyone who can see the plot.
function ChartDataTable({
  series,
  title,
  xLabel,
}: {
  series: Series[];
  title: string | undefined;
  xLabel: string | undefined;
}) {
  const rows = pointRows(series);
  if (rows.length === 0) {
    return null;
  }
  return (
    <table className="sr-only">
      <caption>{title === undefined ? "Plotted data" : `${title}, plotted data`}</caption>
      <thead>
        <tr>
          <th scope="col">{xLabel ?? "x"}</th>
          {series.map((entry) => (
            <th key={entry.label} scope="col">
              {entry.label}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.x}>
            <th scope="row">{row.x}</th>
            {series.map((entry, index) => (
              <td key={entry.label}>{row[`series-${index}`] ?? ""}</td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function CartesianSeries({
  chartType,
  series,
  xLabel,
  yLabel,
}: {
  chartType: string;
  series: Series[];
  xLabel: string | undefined;
  yLabel: string | undefined;
}) {
  const data = pointRows(series);

  if (chartType === "bar") {
    return (
      <ResponsiveContainer height="100%" width="100%">
        <BarChart data={data}>
          <CartesianGrid style={{ stroke: GRID_COLOR }} strokeDasharray="3 3" />
          <XAxis
            axisLine={{ stroke: AXIS_COLOR }}
            dataKey="x"
            domain={["auto", "auto"]}
            height={xLabel === undefined ? undefined : LABELLED_X_AXIS_HEIGHT}
            label={xAxisLabel(xLabel)}
            tick={{ fill: AXIS_COLOR }}
            tickLine={{ stroke: AXIS_COLOR }}
            tickCount={MAX_X_AXIS_TICKS}
            type="number"
          />
          <YAxis
            axisLine={{ stroke: AXIS_COLOR }}
            label={yAxisLabel(yLabel)}
            tick={{ fill: AXIS_COLOR }}
            tickLine={{ stroke: AXIS_COLOR }}
            width={yLabel === undefined ? undefined : LABELLED_Y_AXIS_WIDTH}
          />
          <Tooltip contentStyle={TOOLTIP_CONTENT_STYLE} itemStyle={TOOLTIP_ITEM_STYLE} />
          {series.map((entry, index) => (
            <Bar
              activeBar={{ className: seriesFillClass(index) }}
              className={seriesFillClass(index)}
              dataKey={`series-${index}`}
              key={entry.label}
              name={entry.label}
            >
              {data.map((row, rowIndex) => (
                <Cell className={seriesFillClass(index)} key={`${row.x}-${rowIndex}`} />
              ))}
            </Bar>
          ))}
        </BarChart>
      </ResponsiveContainer>
    );
  }
  return (
    <ResponsiveContainer height="100%" width="100%">
      <LineChart data={data}>
        <CartesianGrid style={{ stroke: GRID_COLOR }} strokeDasharray="3 3" />
        <XAxis
          axisLine={{ stroke: AXIS_COLOR }}
          dataKey="x"
          domain={["auto", "auto"]}
          height={xLabel === undefined ? undefined : LABELLED_X_AXIS_HEIGHT}
          label={xAxisLabel(xLabel)}
          tick={{ fill: AXIS_COLOR }}
          tickLine={{ stroke: AXIS_COLOR }}
          tickCount={MAX_X_AXIS_TICKS}
          type="number"
        />
        <YAxis
          axisLine={{ stroke: AXIS_COLOR }}
          label={yAxisLabel(yLabel)}
          tick={{ fill: AXIS_COLOR }}
          tickLine={{ stroke: AXIS_COLOR }}
          width={yLabel === undefined ? undefined : LABELLED_Y_AXIS_WIDTH}
        />
        <Tooltip contentStyle={TOOLTIP_CONTENT_STYLE} itemStyle={TOOLTIP_ITEM_STYLE} />
        {series.map((entry, index) => (
          // Recharts Line.defaultProps: activeDot true and stroke #3182bd. Resting dots
          // already take the series token; hover must too, or library-default blue leaks.
          <Line
            activeDot={{ className: seriesMarkerClass(index) }}
            className={lineSeriesClass(index)}
            dataKey={`series-${index}`}
            dot={{ className: seriesMarkerClass(index) }}
            isAnimationActive={false}
            key={entry.label}
            name={entry.label}
            type="monotone"
          />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}

function ScatterSeries({
  series,
  xLabel,
  yLabel,
}: {
  series: Series[];
  xLabel: string | undefined;
  yLabel: string | undefined;
}) {
  return (
    <ResponsiveContainer height="100%" width="100%">
      <ScatterChart>
        <CartesianGrid style={{ stroke: GRID_COLOR }} strokeDasharray="3 3" />
        <XAxis
          axisLine={{ stroke: AXIS_COLOR }}
          dataKey="x"
          height={xLabel === undefined ? undefined : LABELLED_X_AXIS_HEIGHT}
          label={xAxisLabel(xLabel)}
          name={xLabel ?? "x"}
          tick={{ fill: AXIS_COLOR }}
          tickLine={{ stroke: AXIS_COLOR }}
          tickCount={MAX_X_AXIS_TICKS}
          type="number"
        />
        <YAxis
          axisLine={{ stroke: AXIS_COLOR }}
          dataKey="y"
          label={yAxisLabel(yLabel)}
          name={yLabel ?? "y"}
          tick={{ fill: AXIS_COLOR }}
          tickLine={{ stroke: AXIS_COLOR }}
          type="number"
          width={yLabel === undefined ? undefined : LABELLED_Y_AXIS_WIDTH}
        />
        <Tooltip
          contentStyle={TOOLTIP_CONTENT_STYLE}
          cursor={{ style: { stroke: "var(--edge)" } }}
          itemStyle={TOOLTIP_ITEM_STYLE}
        />
        {series.map((entry, index) => (
          <Scatter
            activeShape={{ className: seriesFillClass(index) }}
            className={seriesFillClass(index)}
            data={entry.points}
            key={entry.label}
            name={entry.label}
          />
        ))}
      </ScatterChart>
    </ResponsiveContainer>
  );
}

// Without a position the x title lands in the tick row and reads as one more tick; the y title is
// rotated, so it needs a middle anchor or it runs out of the axis band it is drawn in.
function xAxisLabel(label: string | undefined) {
  return label === undefined
    ? undefined
    : { offset: 0, position: "insideBottom", style: { fill: AXIS_COLOR }, value: label };
}

function yAxisLabel(label: string | undefined) {
  return label === undefined
    ? undefined
    : {
        angle: -90,
        position: "insideLeft",
        style: { fill: AXIS_COLOR, textAnchor: "middle" },
        value: label,
      };
}

function swatchClass(index: number): string {
  return SERIES_SWATCH_CLASSES[index % SERIES_SWATCH_CLASSES.length];
}

function lineSeriesClass(index: number): string {
  return LINE_SERIES_CLASSES[index % LINE_SERIES_CLASSES.length];
}

function seriesFillClass(index: number): string {
  return SERIES_FILL_CLASSES[index % SERIES_FILL_CLASSES.length];
}

function strokeClass(index: number): string {
  return STROKE_CLASSES[index % STROKE_CLASSES.length];
}

function seriesMarkerClass(index: number): string {
  return `${seriesFillClass(index)} ${strokeClass(index)}`;
}

function chartSeries(value: unknown): Series[] {
  return records(value).map((series, index) => ({
    label: optionalString(series, "label") ?? `Series ${index + 1}`,
    points: records(series.points).flatMap(point),
  }));
}

function point(value: Record<string, unknown>): Point[] {
  const x = value.x;
  const y = value.y;
  return typeof x === "number" &&
    Number.isFinite(x) &&
    typeof y === "number" &&
    Number.isFinite(y)
    ? [{ x, y }]
    : [];
}

function pointRows(series: Series[]): Record<string, number>[] {
  const rows = new Map<number, Record<string, number>>();
  for (const [seriesIndex, entry] of series.entries()) {
    for (const point of entry.points) {
      const row = rows.get(point.x) ?? { x: point.x };
      row[`series-${seriesIndex}`] = point.y;
      rows.set(point.x, row);
    }
  }
  return [...rows.values()].sort((left, right) => left.x - right.x);
}

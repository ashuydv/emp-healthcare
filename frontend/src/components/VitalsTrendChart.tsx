import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { VitalsSeries } from "../types/api";

const VITAL_LABELS: Record<string, string> = {
  blood_pressure_systolic: "Systolic BP",
  blood_pressure_diastolic: "Diastolic BP",
  a1c: "A1c",
  weight: "Weight",
};

const VITAL_COLORS: Record<string, string> = {
  blood_pressure_systolic: "#1f6feb",
  blood_pressure_diastolic: "#5aa9f5",
  a1c: "#c2410c",
  weight: "#0f9d78",
};

interface ChartPoint {
  date: string;
  [seriesKey: string]: string | number | null;
}

function buildChartData(series: VitalsSeries[]): ChartPoint[] {
  const pointsByDate = new Map<string, ChartPoint>();

  for (const s of series) {
    for (const point of s.points) {
      if (!point.effective_datetime) continue;
      const dateKey = point.effective_datetime.slice(0, 10);
      const existing = pointsByDate.get(dateKey) ?? { date: dateKey };
      existing[s.vital_type] = point.value;
      pointsByDate.set(dateKey, existing);
    }
  }

  return Array.from(pointsByDate.values()).sort((a, b) => a.date.localeCompare(b.date));
}

function VitalsChartGroup({
  title,
  series,
  unit,
}: {
  title: string;
  series: VitalsSeries[];
  unit: string | null;
}) {
  const data = buildChartData(series);

  if (data.length === 0) {
    return null;
  }

  return (
    <div style={{ marginBottom: 24 }}>
      <div className="section-title">
        {title}
        {unit ? ` (${unit})` : ""}
      </div>
      <ResponsiveContainer width="100%" height={220}>
        <LineChart data={data} margin={{ top: 4, right: 16, left: -12, bottom: 4 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e5e9ed" />
          <XAxis dataKey="date" tick={{ fontSize: 11 }} />
          <YAxis tick={{ fontSize: 11 }} domain={["auto", "auto"]} />
          <Tooltip />
          <Legend wrapperStyle={{ fontSize: 12 }} />
          {series.map((s) => (
            <Line
              key={s.vital_type}
              type="monotone"
              dataKey={s.vital_type}
              name={VITAL_LABELS[s.vital_type] ?? s.vital_type}
              stroke={VITAL_COLORS[s.vital_type] ?? "#666"}
              strokeWidth={2}
              dot={{ r: 3 }}
              connectNulls
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export function VitalsTrendChart({ series }: { series: VitalsSeries[] }) {
  if (series.length === 0) {
    return <p className="empty-state">No vitals recorded for this patient.</p>;
  }

  const bpSeries = series.filter(
    (s) => s.vital_type === "blood_pressure_systolic" || s.vital_type === "blood_pressure_diastolic",
  );
  const a1cSeries = series.filter((s) => s.vital_type === "a1c");
  const weightSeries = series.filter((s) => s.vital_type === "weight");

  return (
    <div>
      <VitalsChartGroup title="Blood Pressure" series={bpSeries} unit={bpSeries[0]?.unit ?? "mmHg"} />
      <VitalsChartGroup title="A1c" series={a1cSeries} unit={a1cSeries[0]?.unit ?? "%"} />
      <VitalsChartGroup title="Weight" series={weightSeries} unit={weightSeries[0]?.unit ?? null} />
    </div>
  );
}

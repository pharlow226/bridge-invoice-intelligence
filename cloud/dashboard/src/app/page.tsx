"use client";

import { useState, useEffect } from "react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import {
  BarChart,
  Bar,
  PieChart,
  Pie,
  LineChart,
  Line,
  Cell,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from "recharts";
import { TrendingUp, AlertCircle, CheckCircle2, Clock } from "lucide-react";

// Pure Typography KPI Card Component
function MetricCard({ label, value, description, tooltip }: {
  label: string;
  value: string | number;
  description?: string;
  tooltip?: string;
}) {
  return (
    <div className="bg-white dark:bg-zinc-900 border border-zinc-200 dark:border-zinc-800 rounded-lg p-4">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium text-zinc-500 dark:text-zinc-400">{label}</span>
        {tooltip && (
          <div className="group relative">
            <span className="text-zinc-400 cursor-help">ⓘ</span>
            <div className="absolute bottom-full left-1/2 transform -translate-x-1/2 mb-2 px-2 py-1 bg-zinc-900 dark:bg-zinc-100 text-white dark:text-zinc-900 text-xs rounded whitespace-nowrap opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none">
              {tooltip}
            </div>
          </div>
        )}
      </div>
      <div className="text-2xl font-semibold text-zinc-900 dark:text-zinc-50 tabular-nums mt-2">
        {value}
      </div>
      {description && (
        <p className="text-xs text-zinc-500 dark:text-zinc-400 mt-1">{description}</p>
      )}
    </div>
  );
}

// Chart Colors (2-color discipline)
const COLORS = {
  primary: "#0284c7", // Sky Blue
  secondary: "#f59e0b", // Amber
  success: "#10b981", // Emerald
  error: "#ef4444", // Red
  neutral: "#71717a", // Zinc
};

export default function DashboardPage() {
  const [dashboardData, setDashboardData] = useState({
    // KPI Metrics
    totalProcessed: 2543,
    thisMonth: 487,
    approvedToday: 23,
    reviewTodayNow: 8,
    averageProcessTime: "1.2m",
    teamMembers: 5,
    successRate: "94.2%",
    duplicatesStopped: 156,

    // Status Distribution
    statusData: [
      { name: "Processed (03)", value: 2389, fill: COLORS.success },
      { name: "Review (04)", value: 128, fill: COLORS.secondary },
      { name: "Failed (05)", value: 26, fill: COLORS.error },
    ],

    // Daily Throughput
    throughputData: [
      { date: "Mon", processed: 320, failed: 12 },
      { date: "Tue", processed: 356, failed: 8 },
      { date: "Wed", processed: 298, failed: 15 },
      { date: "Thu", processed: 412, failed: 10 },
      { date: "Fri", processed: 387, failed: 14 },
      { date: "Sat", processed: 245, failed: 5 },
      { date: "Sun", processed: 123, failed: 3 },
    ],

    // Trend (Last 30 days)
    trendData: [
      { week: "W1", processed: 1240, review: 85 },
      { week: "W2", processed: 1456, review: 92 },
      { week: "W3", processed: 1689, review: 78 },
      { week: "W4", processed: 1987, review: 134 },
    ],

    // Team Activity
    teamData: [
      { name: "John (Admin)", invoices: 456, role: "admin" },
      { name: "Jane (Financial Head)", invoices: 1023, role: "financial_head" },
      { name: "Bob (Analyst)", invoices: 892, role: "analyst" },
      { name: "Alice (Analyst)", invoices: 672, role: "analyst" },
      { name: "Carlos (Analyst)", invoices: 445, role: "analyst" },
    ],

    // Recent Invoices
    recentInvoices: [
      {
        id: "INV-2026-001",
        supplier: "ABC Corp",
        amount: "₦107,500.00",
        date: "2026-12-24",
        status: "03_Processed",
        processTime: "0.8s",
      },
      {
        id: "INV-2026-002",
        supplier: "XYZ Ltd",
        amount: "₦245,300.00",
        date: "2026-12-24",
        status: "04_Human_Review",
        processTime: "1.2s",
      },
      {
        id: "INV-2026-003",
        supplier: "Global Inc",
        amount: "₦89,000.00",
        date: "2026-12-24",
        status: "03_Processed",
        processTime: "0.9s",
      },
      {
        id: "INV-2026-004",
        supplier: "Metro Services",
        amount: "₦156,750.00",
        date: "2026-12-23",
        status: "03_Processed",
        processTime: "1.1s",
      },
      {
        id: "INV-2026-005",
        supplier: "Tech Solutions",
        amount: "₦312,000.00",
        date: "2026-12-23",
        status: "04_Human_Review",
        processTime: "2.1s",
      },
    ],

    // Alerts
    alerts: [
      {
        type: "warning",
        title: "High review queue",
        message: "128 invoices awaiting review. Financial head approval needed.",
      },
      {
        type: "info",
        title: "Duplicates detected",
        message: "156 duplicate invoices detected and skipped this month.",
      },
      {
        type: "success",
        title: "98% approval rate",
        message: "Team is processing invoices efficiently. Only 2% require escalation.",
      },
    ],
  });

  // Fetch dashboard data (placeholder)
  useEffect(() => {
    // In production: fetch from /api/v1/dashboard
  }, []);

  return (
    <div className="max-w-7xl mx-auto p-6 space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-semibold text-zinc-900 dark:text-zinc-50">Dashboard</h1>
        <p className="text-sm text-zinc-500 dark:text-zinc-400 mt-1">
          Invoice validation metrics and team activity
        </p>
      </div>

      {/* KPI Cards - Row 1 */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricCard
          label="Total Processed"
          value={dashboardData.totalProcessed.toLocaleString()}
          description="All time"
          tooltip="Total invoices validated since account creation"
        />
        <MetricCard
          label="This Month"
          value={dashboardData.thisMonth}
          description={`${((dashboardData.thisMonth / 30).toFixed(1))} per day average`}
          tooltip="Invoices processed in December 2026"
        />
        <MetricCard
          label="Approved Today"
          value={dashboardData.approvedToday}
          description="Ready to pay"
          tooltip="Invoices with 03_Processed outcome"
        />
        <MetricCard
          label="Needs Review"
          value={dashboardData.reviewTodayNow}
          description="Requiring attention"
          tooltip="Invoices with 04_Human_Review outcome"
        />
      </div>

      {/* KPI Cards - Row 2 */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricCard
          label="Avg Process Time"
          value={dashboardData.averageProcessTime}
          description="Per invoice"
          tooltip="Average time from upload to validation complete"
        />
        <MetricCard
          label="Team Members"
          value={dashboardData.teamMembers}
          description="Active users"
          tooltip="Members in this workspace"
        />
        <MetricCard
          label="Success Rate"
          value={dashboardData.successRate}
          description="Approval ratio"
          tooltip="Percentage of invoices approved without review"
        />
        <MetricCard
          label="Duplicates Stopped"
          value={dashboardData.duplicatesStopped.toLocaleString()}
          description="This month"
          tooltip="Duplicate invoices detected and skipped"
        />
      </div>

      {/* Charts Row - 2 columns */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Status Distribution Pie Chart */}
        <Card>
          <CardHeader>
            <CardTitle>Outcome Distribution</CardTitle>
            <CardDescription>Invoices by processing result</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={dashboardData.statusData}
                    cx="50%"
                    cy="50%"
                    labelLine={false}
                    label={({ name, value, percent }) =>
                      `${name}: ${value} (${(percent * 100).toFixed(0)}%)`
                    }
                    outerRadius={100}
                    fill="#8884d8"
                    dataKey="value"
                  >
                    {dashboardData.statusData.map((entry, index) => (
                      <Cell key={`cell-${index}`} fill={entry.fill} />
                    ))}
                  </Pie>
                  <Tooltip formatter={(value) => [value, "Count"]} />
                </PieChart>
              </ResponsiveContainer>
            </div>
            <div className="mt-4 space-y-2 text-sm">
              {dashboardData.statusData.map((item) => (
                <div key={item.name} className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <div
                      className="w-3 h-3 rounded-full"
                      style={{ backgroundColor: item.fill }}
                    />
                    <span className="text-zinc-700 dark:text-zinc-300">{item.name}</span>
                  </div>
                  <span className="font-semibold tabular-nums text-zinc-900 dark:text-zinc-50">
                    {item.value}
                  </span>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>

        {/* Daily Throughput Bar Chart */}
        <Card>
          <CardHeader>
            <CardTitle>Weekly Throughput</CardTitle>
            <CardDescription>Processed vs failed invoices by day</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={dashboardData.throughputData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f4f4f5" />
                  <XAxis dataKey="date" stroke="#71717a" fontSize={12} tickLine={false} axisLine={false} />
                  <YAxis stroke="#71717a" fontSize={12} tickLine={false} axisLine={false} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#ffffff",
                      border: "1px solid #e5e7eb",
                      borderRadius: "4px",
                    }}
                    formatter={(value) => [value, ""]}
                  />
                  <Legend />
                  <Bar dataKey="processed" fill={COLORS.primary} name="Processed" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="failed" fill={COLORS.error} name="Failed" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Trend Chart - Full Width */}
      <Card>
        <CardHeader>
          <CardTitle>Processing Trend</CardTitle>
          <CardDescription>Last 4 weeks of invoice processing</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={dashboardData.trendData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f4f4f5" />
                <XAxis dataKey="week" stroke="#71717a" fontSize={12} tickLine={false} axisLine={false} />
                <YAxis stroke="#71717a" fontSize={12} tickLine={false} axisLine={false} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#ffffff",
                    border: "1px solid #e5e7eb",
                    borderRadius: "4px",
                  }}
                />
                <Legend />
                <Line
                  type="monotone"
                  dataKey="processed"
                  stroke={COLORS.primary}
                  strokeWidth={2}
                  name="Processed"
                  dot={false}
                />
                <Line
                  type="monotone"
                  dataKey="review"
                  stroke={COLORS.secondary}
                  strokeWidth={2}
                  name="Needs Review"
                  dot={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </CardContent>
      </Card>

      {/* Alerts */}
      {dashboardData.alerts.length > 0 && (
        <div className="space-y-3">
          {dashboardData.alerts.map((alert, index) => (
            <div
              key={index}
              className={`flex gap-3 p-4 rounded-lg border ${
                alert.type === "warning"
                  ? "border-amber-200 bg-amber-50/50 dark:border-amber-900/50 dark:bg-amber-950/20"
                  : alert.type === "error"
                  ? "border-red-200 bg-red-50/50 dark:border-red-900/50 dark:bg-red-950/20"
                  : "border-emerald-200 bg-emerald-50/50 dark:border-emerald-900/50 dark:bg-emerald-950/20"
              }`}
            >
              <div className="flex-shrink-0">
                {alert.type === "warning" && (
                  <AlertCircle className="w-5 h-5 text-amber-600 dark:text-amber-400" />
                )}
                {alert.type === "error" && (
                  <AlertCircle className="w-5 h-5 text-red-600 dark:text-red-400" />
                )}
                {alert.type === "success" && (
                  <CheckCircle2 className="w-5 h-5 text-emerald-600 dark:text-emerald-400" />
                )}
              </div>
              <div className="flex-1">
                <p className={`text-sm font-semibold ${
                  alert.type === "warning"
                    ? "text-amber-900 dark:text-amber-200"
                    : alert.type === "error"
                    ? "text-red-900 dark:text-red-200"
                    : "text-emerald-900 dark:text-emerald-200"
                }`}>
                  {alert.title}
                </p>
                <p className={`text-sm mt-1 ${
                  alert.type === "warning"
                    ? "text-amber-800 dark:text-amber-300"
                    : alert.type === "error"
                    ? "text-red-800 dark:text-red-300"
                    : "text-emerald-800 dark:text-emerald-300"
                }`}>
                  {alert.message}
                </p>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Team Activity */}
      <Card>
        <CardHeader>
          <CardTitle>Team Activity</CardTitle>
          <CardDescription>Invoices processed by team member</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="space-y-3">
            {dashboardData.teamData.map((member) => (
              <div key={member.name} className="flex items-center justify-between gap-4">
                <div className="flex-1">
                  <p className="text-sm font-medium text-zinc-900 dark:text-zinc-50">
                    {member.name}
                  </p>
                  <div className="mt-1 h-2 bg-zinc-100 dark:bg-zinc-800 rounded-full overflow-hidden">
                    <div
                      className="h-full bg-zinc-900 dark:bg-zinc-50"
                      style={{
                        width: `${(member.invoices / 1023) * 100}%`,
                      }}
                    />
                  </div>
                </div>
                <div className="text-sm font-semibold text-zinc-900 dark:text-zinc-50 tabular-nums">
                  {member.invoices}
                </div>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

      {/* Recent Invoices Table */}
      <Card>
        <CardHeader>
          <CardTitle>Recent Invoices</CardTitle>
          <CardDescription>Latest 5 processed invoices</CardDescription>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Invoice #</TableHead>
                <TableHead>Supplier</TableHead>
                <TableHead>Amount</TableHead>
                <TableHead>Date</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className="text-right">Process Time</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {dashboardData.recentInvoices.map((invoice) => (
                <TableRow key={invoice.id}>
                  <TableCell className="font-medium text-sm">{invoice.id}</TableCell>
                  <TableCell className="text-sm">{invoice.supplier}</TableCell>
                  <TableCell className="text-sm font-semibold tabular-nums">{invoice.amount}</TableCell>
                  <TableCell className="text-sm text-zinc-500">
                    {new Date(invoice.date).toLocaleDateString()}
                  </TableCell>
                  <TableCell>
                    <Badge
                      variant="outline"
                      className={
                        invoice.status === "03_Processed"
                          ? "bg-emerald-500/10 text-emerald-700 border-emerald-200 dark:border-emerald-800 dark:text-emerald-400"
                          : "bg-amber-500/10 text-amber-700 border-amber-200 dark:border-amber-800 dark:text-amber-400"
                      }
                    >
                      {invoice.status === "03_Processed" ? "Approved" : "Review"}
                    </Badge>
                  </TableCell>
                  <TableCell className="text-right text-sm font-medium text-zinc-700 dark:text-zinc-300 tabular-nums">
                    {invoice.processTime}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}

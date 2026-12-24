"use client";

import { useState, useEffect } from "react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Button } from "@/components/ui/button";
import {
  AlertCircle,
  CheckCircle2,
  InfoIcon,
  LogIn,
  LogOut,
  FileText,
  Users,
  Settings,
  Eye,
  Clock,
  User
} from "lucide-react";

type AuditAction =
  | "user_signup"
  | "user_login"
  | "invoice_validated"
  | "invoice_approved"
  | "invoice_rejected"
  | "member_invited"
  | "member_joined"
  | "settings_changed"
  | "duplicate_detected";

type AuditLevel = "info" | "warning" | "error" | "success";

interface AuditEntry {
  id: string;
  timestamp: string;
  user_name: string;
  user_role: string;
  action: AuditAction;
  level: AuditLevel;
  resource_type: string;
  resource_name?: string;
  details?: Record<string, any>;
}

function getActionIcon(action: AuditAction) {
  switch (action) {
    case "user_signup":
    case "user_login":
      return <LogIn className="w-4 h-4" />;
    case "user_logout":
      return <LogOut className="w-4 h-4" />;
    case "invoice_validated":
    case "invoice_approved":
      return <CheckCircle2 className="w-4 h-4" />;
    case "invoice_rejected":
      return <AlertCircle className="w-4 h-4" />;
    case "member_invited":
    case "member_joined":
      return <Users className="w-4 h-4" />;
    case "settings_changed":
      return <Settings className="w-4 h-4" />;
    case "duplicate_detected":
      return <Eye className="w-4 h-4" />;
    default:
      return <InfoIcon className="w-4 h-4" />;
  }
}

function getActionLabel(action: AuditAction): string {
  return action
    .split("_")
    .map(w => w.charAt(0).toUpperCase() + w.slice(1))
    .join(" ");
}

function getLevelBadgeColor(level: AuditLevel): string {
  switch (level) {
    case "success":
      return "bg-emerald-500/10 text-emerald-700 border-emerald-200 dark:border-emerald-800 dark:text-emerald-400";
    case "warning":
      return "bg-amber-500/10 text-amber-700 border-amber-200 dark:border-amber-800 dark:text-amber-400";
    case "error":
      return "bg-red-500/10 text-red-700 border-red-200 dark:border-red-800 dark:text-red-400";
    default:
      return "bg-zinc-500/10 text-zinc-700 border-zinc-200 dark:border-zinc-800 dark:text-zinc-400";
  }
}

export default function AuditPage() {
  const [entries, setEntries] = useState<AuditEntry[]>([]);
  const [filteredEntries, setFilteredEntries] = useState<AuditEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [userRole, setUserRole] = useState("analyst");
  const [canSeeAll, setCanSeeAll] = useState(false);

  // Filters
  const [actionFilter, setActionFilter] = useState("");
  const [userFilter, setUserFilter] = useState("");
  const [daysFilter, setDaysFilter] = useState("7");

  // Mock data
  const mockEntries: AuditEntry[] = [
    {
      id: "audit_000001",
      timestamp: "2026-12-24T14:30:00Z",
      user_name: "Jane Financial",
      user_role: "financial_head",
      action: "invoice_approved",
      level: "success",
      resource_type: "invoice",
      resource_name: "INV-2026-001",
      details: { amount: "₦107,500.00", comment: "Ready for payment" },
    },
    {
      id: "audit_000002",
      timestamp: "2026-12-24T14:15:00Z",
      user_name: "Bob Analyst",
      user_role: "analyst",
      action: "invoice_validated",
      level: "success",
      resource_type: "invoice",
      resource_name: "INV-2026-002",
      details: { outcome: "04_Human_Review" },
    },
    {
      id: "audit_000003",
      timestamp: "2026-12-24T13:45:00Z",
      user_name: "John Admin",
      user_role: "admin",
      action: "member_invited",
      level: "info",
      resource_type: "member",
      details: { invited_email: "alice@company.com", role: "analyst" },
    },
    {
      id: "audit_000004",
      timestamp: "2026-12-24T13:30:00Z",
      user_name: "Jane Financial",
      user_role: "financial_head",
      action: "settings_changed",
      level: "info",
      resource_type: "config",
      details: { setting: "invoice_notification", old_value: "email", new_value: "email,slack" },
    },
    {
      id: "audit_000005",
      timestamp: "2026-12-24T12:00:00Z",
      user_name: "Bob Analyst",
      user_role: "analyst",
      action: "duplicate_detected",
      level: "warning",
      resource_type: "invoice",
      details: { original_id: "INV-2026-001", duplicate_count: 3 },
    },
    {
      id: "audit_000006",
      timestamp: "2026-12-24T10:30:00Z",
      user_name: "Jane Financial",
      user_role: "financial_head",
      action: "user_login",
      level: "info",
      resource_type: "user",
      details: { ip_address: "192.168.1.100" },
    },
  ];

  // Fetch audit entries
  useEffect(() => {
    setLoading(true);
    // Simulate fetch from /api/v1/audit
    setTimeout(() => {
      setEntries(mockEntries);
      // Determine if current user can see all (simulated as financial_head)
      const isFinancialHead = userRole === "financial_head" || userRole === "admin";
      setCanSeeAll(isFinancialHead);
      setLoading(false);
    }, 500);
  }, [userRole]);

  // Apply filters
  useEffect(() => {
    let filtered = entries;

    // Role-based access: Financial Head sees all, others see only their own
    if (!canSeeAll) {
      filtered = filtered.filter(e => e.user_name === "Bob Analyst"); // Simulated current user
    }

    // Action filter
    if (actionFilter) {
      filtered = filtered.filter(e => e.action === actionFilter);
    }

    // User filter
    if (userFilter) {
      filtered = filtered.filter(e =>
        e.user_name.toLowerCase().includes(userFilter.toLowerCase())
      );
    }

    // Days filter
    const daysAgo = parseInt(daysFilter);
    if (daysAgo > 0) {
      const cutoffDate = new Date();
      cutoffDate.setDate(cutoffDate.getDate() - daysAgo);
      filtered = filtered.filter(e => new Date(e.timestamp) >= cutoffDate);
    }

    setFilteredEntries(filtered);
  }, [entries, actionFilter, userFilter, daysFilter, canSeeAll]);

  const uniqueActions = Array.from(new Set(entries.map(e => e.action)));
  const uniqueUsers = Array.from(new Set(entries.map(e => e.user_name)));

  return (
    <div className="max-w-7xl mx-auto p-6 space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-semibold text-zinc-900 dark:text-zinc-50">Audit Trail</h1>
        <p className="text-sm text-zinc-500 dark:text-zinc-400 mt-1">
          {canSeeAll
            ? "View all team member activity and system events"
            : "View your own activity and system events"}
        </p>
      </div>

      {/* Access Control Info */}
      {canSeeAll && (
        <div className="rounded-md border border-emerald-200 bg-emerald-50/50 p-4 dark:border-emerald-900/50 dark:bg-emerald-950/20">
          <p className="text-sm text-emerald-700 dark:text-emerald-400">
            <strong>Financial Head View:</strong> You can see activity from all team members in this workspace.
          </p>
        </div>
      )}

      {!canSeeAll && (
        <div className="rounded-md border border-zinc-200 bg-zinc-50/50 p-4 dark:border-zinc-800 dark:bg-zinc-900/20">
          <p className="text-sm text-zinc-700 dark:text-zinc-300">
            <strong>Your View:</strong> You can only see your own activity. Contact a Financial Head to view team activity.
          </p>
        </div>
      )}

      {/* Filters */}
      <Card>
        <CardHeader>
          <CardTitle>Filters</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {/* Days Filter */}
            <div className="space-y-2">
              <label className="text-sm font-medium text-zinc-900 dark:text-zinc-50">Time Range</label>
              <Select value={daysFilter} onValueChange={setDaysFilter}>
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="1">Last 24 hours</SelectItem>
                  <SelectItem value="7">Last 7 days</SelectItem>
                  <SelectItem value="30">Last 30 days</SelectItem>
                  <SelectItem value="0">All time</SelectItem>
                </SelectContent>
              </Select>
            </div>

            {/* Action Filter */}
            <div className="space-y-2">
              <label className="text-sm font-medium text-zinc-900 dark:text-zinc-50">Action</label>
              <Select value={actionFilter} onValueChange={setActionFilter}>
                <SelectTrigger>
                  <SelectValue placeholder="All actions" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="">All actions</SelectItem>
                  {uniqueActions.map(action => (
                    <SelectItem key={action} value={action}>
                      {getActionLabel(action as AuditAction)}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            {/* User Filter (Financial Head only) */}
            {canSeeAll && (
              <div className="space-y-2">
                <label className="text-sm font-medium text-zinc-900 dark:text-zinc-50">User</label>
                <Select value={userFilter} onValueChange={setUserFilter}>
                  <SelectTrigger>
                    <SelectValue placeholder="All users" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="">All users</SelectItem>
                    {uniqueUsers.map(user => (
                      <SelectItem key={user} value={user}>
                        {user}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            )}
          </div>

          <div className="text-sm text-zinc-500">
            Showing {filteredEntries.length} of {entries.length} entries
          </div>
        </CardContent>
      </Card>

      {/* Audit Table */}
      <Card>
        <CardHeader>
          <CardTitle>Activity Log</CardTitle>
          <CardDescription>Complete audit trail of system and user actions</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-12"></TableHead>
                  <TableHead>Time</TableHead>
                  <TableHead>User</TableHead>
                  <TableHead>Action</TableHead>
                  <TableHead>Resource</TableHead>
                  <TableHead>Details</TableHead>
                  <TableHead className="text-right">Level</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {loading ? (
                  <TableRow>
                    <TableCell colSpan={7} className="text-center py-8">
                      <p className="text-zinc-500">Loading audit trail...</p>
                    </TableCell>
                  </TableRow>
                ) : filteredEntries.length === 0 ? (
                  <TableRow>
                    <TableCell colSpan={7} className="text-center py-8">
                      <p className="text-zinc-500">No matching entries found</p>
                    </TableCell>
                  </TableRow>
                ) : (
                  filteredEntries.map((entry) => (
                    <TableRow key={entry.id}>
                      <TableCell className="text-zinc-500">
                        {getActionIcon(entry.action)}
                      </TableCell>
                      <TableCell className="text-sm text-zinc-500 whitespace-nowrap">
                        {new Date(entry.timestamp).toLocaleString()}
                      </TableCell>
                      <TableCell className="text-sm font-medium">
                        <div>
                          <p>{entry.user_name}</p>
                          <p className="text-xs text-zinc-500 capitalize">{entry.user_role.replace("_", " ")}</p>
                        </div>
                      </TableCell>
                      <TableCell className="text-sm">
                        {getActionLabel(entry.action)}
                      </TableCell>
                      <TableCell className="text-sm">
                        <div>
                          <p className="font-medium capitalize">{entry.resource_type}</p>
                          {entry.resource_name && (
                            <p className="text-xs text-zinc-500">{entry.resource_name}</p>
                          )}
                        </div>
                      </TableCell>
                      <TableCell className="text-sm text-zinc-700 dark:text-zinc-300 max-w-xs">
                        {entry.details && Object.entries(entry.details).length > 0 ? (
                          <ul className="text-xs space-y-1">
                            {Object.entries(entry.details).slice(0, 2).map(([key, value]) => (
                              <li key={key}>
                                <strong>{key}:</strong> {JSON.stringify(value).substring(0, 30)}
                                {JSON.stringify(value).length > 30 ? "..." : ""}
                              </li>
                            ))}
                          </ul>
                        ) : (
                          "-"
                        )}
                      </TableCell>
                      <TableCell className="text-right">
                        <Badge
                          variant="outline"
                          className={getLevelBadgeColor(entry.level)}
                        >
                          {entry.level.charAt(0).toUpperCase() + entry.level.slice(1)}
                        </Badge>
                      </TableCell>
                    </TableRow>
                  ))
                )}
              </TableBody>
            </Table>
          </div>
        </CardContent>
      </Card>

      {/* Export Button */}
      <div className="flex justify-end">
        <Button variant="outline">
          Download as CSV
        </Button>
      </div>
    </div>
  );
}

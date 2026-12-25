import type { ReactNode } from "react";
import { Sidebar, SidebarTrigger, SidebarContent, SidebarMenu, SidebarMenuItem, SidebarMenuButton } from "@/components/ui/sidebar";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { Check, FileText, Settings, BarChart3, Users, LogOut, Clock } from "lucide-react";

interface LayoutProps {
  children: ReactNode;
}

export function AppLayout({ children }: LayoutProps) {
  return (
    <div className="flex h-screen bg-zinc-50 dark:bg-zinc-950">
      <Sidebar collapsible="icon" className="border-r border-zinc-200 dark:border-zinc-800">
        <SidebarContent>
          <SidebarMenu>
            {/* Logo */}
            <SidebarMenuItem className="mb-6">
              <div className="flex items-center gap-2 px-2 py-2">
                <div className="w-8 h-8 rounded bg-zinc-900 dark:bg-zinc-50 flex items-center justify-center">
                  <Check className="w-4 h-4 text-white dark:text-zinc-900" />
                </div>
                <span className="text-sm font-semibold hidden group-data-[state=expanded]:block">Bridge</span>
              </div>
            </SidebarMenuItem>

            {/* Navigation */}
            {[
              { icon: FileText, label: "Invoices", href: "/invoices" },
              { icon: BarChart3, label: "Analytics", href: "/analytics" },
              { icon: Users, label: "Team", href: "/team" },
              { icon: Clock, label: "Activity Log", href: "/activity" },
              { icon: Settings, label: "Settings", href: "/settings" },
            ].map((item) => (
              <SidebarMenuItem key={item.label}>
                <Tooltip>
                  <TooltipTrigger asChild>
                    <SidebarMenuButton asChild>
                      <a href={item.href} className="flex items-center gap-2">
                        <item.icon className="w-4 h-4" />
                        <span className="hidden group-data-[state=expanded]:inline">{item.label}</span>
                      </a>
                    </SidebarMenuButton>
                  </TooltipTrigger>
                  <TooltipContent side="right">{item.label}</TooltipContent>
                </Tooltip>
              </SidebarMenuItem>
            ))}

            {/* Logout */}
            <SidebarMenuItem className="mt-auto">
              <Tooltip>
                <TooltipTrigger asChild>
                  <SidebarMenuButton asChild>
                    <button className="flex items-center gap-2 text-red-600 dark:text-red-400">
                      <LogOut className="w-4 h-4" />
                      <span className="hidden group-data-[state=expanded]:inline text-xs">Sign Out</span>
                    </button>
                  </SidebarMenuButton>
                </TooltipTrigger>
                <TooltipContent side="right">Sign Out</TooltipContent>
              </Tooltip>
            </SidebarMenuItem>
          </SidebarMenu>
        </SidebarContent>
      </Sidebar>

      {/* Main Content */}
      <div className="flex-1 flex flex-col overflow-hidden">
        {/* Header */}
        <header className="h-14 border-b border-zinc-200 bg-white dark:bg-zinc-900 dark:border-zinc-800 flex items-center px-6 gap-4">
          <SidebarTrigger className="p-2 hover:bg-zinc-100 dark:hover:bg-zinc-800 rounded" />
          <h1 className="text-sm font-semibold text-zinc-900 dark:text-zinc-50">Financial Dashboard</h1>
        </header>

        {/* Content */}
        <main className="flex-1 overflow-auto bg-zinc-50 dark:bg-zinc-950">
          <div className="max-w-7xl mx-auto p-6 space-y-6">
            {children}
          </div>
        </main>
      </div>
    </div>
  );
}

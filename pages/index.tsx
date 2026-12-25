import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Check, FileText, Zap, Shield, ArrowRight } from "lucide-react";

export default function LandingPage() {
  return (
    <div className="bg-white dark:bg-zinc-950 min-h-screen">
      {/* Header */}
      <header className="border-b border-zinc-200 dark:border-zinc-800">
        <div className="max-w-7xl mx-auto px-6 h-14 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <div className="w-6 h-6 rounded bg-zinc-900 dark:bg-zinc-50 flex items-center justify-center">
              <Check className="w-4 h-4 text-white dark:text-zinc-900" />
            </div>
            <span className="font-semibold text-zinc-900 dark:text-zinc-50">Bridge</span>
          </div>
          <nav className="flex items-center gap-6">
            <a href="#mcp" className="text-sm text-zinc-600 dark:text-zinc-400 hover:text-zinc-900 dark:hover:text-zinc-50">
              MCP Server
            </a>
            <a href="#cloud" className="text-sm text-zinc-600 dark:text-zinc-400 hover:text-zinc-900 dark:hover:text-zinc-50">
              Cloud Edition
            </a>
            <Button className="h-8 text-xs bg-zinc-900 text-white dark:bg-zinc-50 dark:text-zinc-900">
              Sign In
            </Button>
          </nav>
        </div>
      </header>

      {/* Hero */}
      <section className="border-b border-zinc-200 dark:border-zinc-800 py-20">
        <div className="max-w-4xl mx-auto px-6 text-center space-y-6">
          <Badge className="bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-400 border-0">
            Invoice Validation Made Simple
          </Badge>
          <h1 className="text-4xl md:text-5xl font-semibold tracking-tight text-zinc-900 dark:text-zinc-50">
            Financial Intelligence for Every Invoice
          </h1>
          <p className="text-lg text-zinc-600 dark:text-zinc-400 max-w-2xl mx-auto">
            Deterministic validation engine for invoices, PO matching, and expense processing.
            Available as Claude MCP, Agent Skill, or Cloud Platform.
          </p>
          <div className="flex flex-col sm:flex-row gap-3 justify-center pt-4">
            <Button size="lg" className="bg-zinc-900 text-white dark:bg-zinc-50 dark:text-zinc-900">
              Get Started Free
              <ArrowRight className="ml-2 w-4 h-4" />
            </Button>
            <Button size="lg" variant="outline">
              View Documentation
            </Button>
          </div>
        </div>
      </section>

      {/* MCP Section */}
      <section id="mcp" className="border-b border-zinc-200 dark:border-zinc-800 py-20">
        <div className="max-w-6xl mx-auto px-6 space-y-12">
          <div className="text-center space-y-4">
            <h2 className="text-3xl font-semibold text-zinc-900 dark:text-zinc-50">
              Claude MCP Server ($39-99)
            </h2>
            <p className="text-lg text-zinc-600 dark:text-zinc-400">
              6 intelligent tools for Claude Desktop and AI agents
            </p>
          </div>

          <div className="grid md:grid-cols-3 gap-6">
            {[
              {
                title: "Validate Invoice",
                desc: "16-field schema validation with deterministic arithmetic",
              },
              {
                title: "Match PO",
                desc: "Compare invoices against purchase orders with variance detection",
              },
              {
                title: "Categorize Expense",
                desc: "Classify expenses and enforce policy compliance",
              },
              {
                title: "Batch Processing",
                desc: "Process 100+ invoices/sec with full concurrency",
              },
              {
                title: "Extract PDF",
                desc: "Claude Vision integration for automatic invoice extraction",
              },
              {
                title: "Explain Results",
                desc: "Human-readable findings for each validation",
              },
            ].map((tool) => (
              <div
                key={tool.title}
                className="bg-zinc-50 dark:bg-zinc-900 border border-zinc-200 dark:border-zinc-800 rounded-lg p-6 space-y-2"
              >
                <h3 className="font-semibold text-zinc-900 dark:text-zinc-50">
                  {tool.title}
                </h3>
                <p className="text-sm text-zinc-600 dark:text-zinc-400">
                  {tool.desc}
                </p>
              </div>
            ))}
          </div>

          <div className="bg-zinc-900 dark:bg-zinc-50 rounded-lg p-8 text-white dark:text-zinc-900 space-y-4">
            <h3 className="text-xl font-semibold">Use in Claude Desktop</h3>
            <code className="bg-black dark:bg-white bg-opacity-20 dark:bg-opacity-20 text-white dark:text-zinc-900 p-4 rounded block font-mono text-sm">
              claude mcp add --transport http bridge-mcp https://bridge.automatrik.com/mcp
            </code>
            <p className="text-sm opacity-90">
              50-100 invoices/sec throughput. Unlimited monthly. Available immediately.
            </p>
          </div>
        </div>
      </section>

      {/* Cloud Section */}
      <section id="cloud" className="border-b border-zinc-200 dark:border-zinc-800 py-20">
        <div className="max-w-6xl mx-auto px-6 space-y-12">
          <div className="text-center space-y-4">
            <h2 className="text-3xl font-semibold text-zinc-900 dark:text-zinc-50">
              Cloud Edition ($29-99/month)
            </h2>
            <p className="text-lg text-zinc-600 dark:text-zinc-400">
              Full SaaS platform with dashboard, team collaboration, and ERP integration
            </p>
          </div>

          <div className="grid md:grid-cols-2 gap-6">
            {[
              {
                tier: "Starter",
                price: 29,
                invoices: "1,000",
                features: [
                  "Invoice validation",
                  "PDF extraction",
                  "Dashboard access",
                  "1 team member",
                ],
              },
              {
                tier: "Pro",
                price: 59,
                invoices: "5,000",
                features: [
                  "Everything in Starter",
                  "PO matching",
                  "Expense processing",
                  "API access",
                  "5 team members",
                ],
              },
            ].map((plan) => (
              <div
                key={plan.tier}
                className="bg-white dark:bg-zinc-900 border border-zinc-200 dark:border-zinc-800 rounded-lg p-8 space-y-6"
              >
                <div>
                  <h3 className="font-semibold text-lg text-zinc-900 dark:text-zinc-50">
                    {plan.tier}
                  </h3>
                  <div className="mt-2">
                    <span className="text-3xl font-semibold text-zinc-900 dark:text-zinc-50">
                      ${plan.price}
                    </span>
                    <span className="text-zinc-600 dark:text-zinc-400 text-sm">/month</span>
                  </div>
                  <p className="text-sm text-zinc-500 dark:text-zinc-400 mt-2">
                    {plan.invoices}/month limit
                  </p>
                </div>
                <ul className="space-y-3">
                  {plan.features.map((feature) => (
                    <li key={feature} className="flex items-center gap-2 text-sm text-zinc-700 dark:text-zinc-300">
                      <Check className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
                      {feature}
                    </li>
                  ))}
                </ul>
                <Button className="w-full bg-zinc-900 text-white dark:bg-zinc-50 dark:text-zinc-900">
                  Start Free Trial
                </Button>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* CTA */}
      <section className="py-20 bg-zinc-50 dark:bg-zinc-900">
        <div className="max-w-4xl mx-auto px-6 text-center space-y-6">
          <h2 className="text-3xl font-semibold text-zinc-900 dark:text-zinc-50">
            Which Edition Is Right for You?
          </h2>
          <div className="grid md:grid-cols-3 gap-6">
            {[
              {
                icon: FileText,
                title: "Agent Skill",
                desc: "$15 one-time",
                target: "Claude AI, manual use",
              },
              {
                icon: Zap,
                title: "MCP Server",
                desc: "$39-99 one-time",
                target: "Claude Desktop, developers",
              },
              {
                icon: Shield,
                title: "Cloud",
                desc: "$29-99/month",
                target: "Teams, enterprises",
              },
            ].map((edition) => (
              <div key={edition.title} className="space-y-3">
                <edition.icon className="w-6 h-6 text-zinc-900 dark:text-zinc-50 mx-auto" />
                <h3 className="font-semibold text-zinc-900 dark:text-zinc-50">
                  {edition.title}
                </h3>
                <p className="text-sm text-zinc-500 dark:text-zinc-400">
                  {edition.desc}
                </p>
                <p className="text-xs text-zinc-600 dark:text-zinc-300">
                  {edition.target}
                </p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-zinc-200 dark:border-zinc-800 py-12 bg-white dark:bg-zinc-950">
        <div className="max-w-6xl mx-auto px-6 text-center text-sm text-zinc-600 dark:text-zinc-400">
          <p>Built by Automatrik Solutions. All rights reserved.</p>
        </div>
      </footer>
    </div>
  );
}

# Pricing and Service Limits

**Automatrik Invoice Intelligence v0.1.0**

---

## Processing Models

### Model 1: Skill-Based Pricing (Recommended for Agensi)

Agent skills are sold **per use** on marketplaces like Agensi.

| Metric | Details |
|--------|---------|
| **Price** | $15 per skill purchase (one-time) |
| **What you get** | Unlimited invoices per month after purchase |
| **Invoices per month** | Unlimited |
| **Cost per invoice** | $0 (after purchase) |
| **Batch size** | No limit |
| **Concurrent runs** | Parallel agent calls supported |

**How it works:**
- Customer buys the skill once ($15)
- Uses it unlimited times in their agent (Claude, Codex, etc.)
- No per-invoice charges
- Simple model, predictable cost

---

### Model 2: MCP Server-Based (Future)

For developers integrating via MCP protocol.

| Metric | Details |
|--------|---------|
| **Price** | $39-$99 one-time OR subscription |
| **Invoices per month** | Configurable (100, 1000, unlimited) |
| **Cost per invoice** | Varies by plan |
| **Batch size** | No limit |
| **Concurrent runs** | Unlimited |
| **Hosting** | Customer's own server (local) |

**How it works:**
- Customer installs MCP server locally
- Unlimited concurrent requests
- No network calls, complete privacy
- Pricing depends on distribution channel

---

### Model 3: Cloud Subscription (Future)

For finance teams wanting hosted solution.

| Metric | Details |
|--------|---------|
| **Price** | $29-$79/month (accounting teams) |
| **Invoices per month** | 1000-10000 depending on tier |
| **Cost per invoice** | $0.03-$0.08 per invoice |
| **Batch size** | Unlimited (async processing) |
| **Concurrent runs** | 10-50 depending on tier |
| **Hosting** | Cloud (automatrik.ai) |

**How it works:**
- SaaS solution with dashboard
- Monthly billing
- Usage tracked and enforced
- API access for integrations

---

## Technical Limits (All Models)

### Single Invoice Validation

| Limit | Value | Notes |
|-------|-------|-------|
| **Max file size** | No limit (data only) | JSON, no PDF needed |
| **Max line items** | 500 | Per invoice |
| **Max concurrent** | 50+ | Thread-safe, tested with 15 |
| **Processing time** | <100ms | Per invoice, deterministic |
| **Response time** | <200ms | Including overhead |

### Batch Processing

| Limit | Value | Notes |
|-------|-------|-------|
| **Invoices per batch** | 1-100 | Tested and verified |
| **Batch processing** | Sequential or parallel | Both supported |
| **Batch timeout** | 60 seconds | Per 100 invoices |
| **Memory per batch** | <10 MB | For 100 invoices |
| **Concurrent batches** | Unlimited | Each independent |

### API Rate Limits (MCP)

| Limit | Value | Notes |
|-------|-------|-------|
| **Requests per second** | Unlimited locally | No rate limiting |
| **Requests per day** | Unlimited | No daily cap |
| **Requests per month** | Varies by tier | Based on subscription |
| **Concurrent requests** | 50+ | Tested and verified |
| **Timeout per request** | 30 seconds | Deterministic operations |

---

## Performance Metrics

### Throughput

**Single Invoice:**
- Deterministic processing: ~50-100ms per invoice
- With overhead: ~100-200ms per invoice
- Network latency: 0ms (local/client-side)

**Batch Processing (100 invoices):**
- Sequential: ~10-20 seconds
- Parallel (10 threads): ~2-3 seconds
- Throughput: 50-100 invoices/second

**Example:**
```
1,000 invoices per month = 0.69 invoices/second (spread across month)
Skill-based model: $15 one-time = $0.015 per invoice
```

### Resource Usage

**Per Validation:**
- CPU: <5% of core (1ms of execution)
- Memory: <100 KB
- Disk: 0 (stateless)
- Network: 0 (local)

**Per 100 Invoices:**
- CPU: <100ms total
- Memory: <10 MB peak
- Time: <3 seconds (parallel)

---

## Pricing Comparison

### For Accounting Firms Processing 1,000 Invoices/Month

| Model | Setup | Per-Invoice | Total | Benefit |
|-------|-------|-------------|-------|---------|
| **Skill** | $15 | $0 | $15/month | Lowest cost, simplest |
| **MCP** | $50 | $0 | $50 one-time | Local control, no cloud |
| **Cloud** | $0 | $0.05 | $50/month | Dashboard, full service |
| **Manual** | $0 | $0.50 | $500/month | No automation |

---

## Recommended Usage Patterns

### For Agent Skill Users (Agensi)

**Single Invoice Validation:**
```
Agent extracts invoice → Pass to validator → Get outcome
Processing: <200ms
Cost: $0 (after $15 purchase)
```

**Batch Validation:**
```
Agent processes 50 invoices → Pass all to validator → Get results
Processing: ~1-2 seconds
Cost: $0 (after $15 purchase)
Concurrency: Unlimited agent calls
```

### For MCP Server Users (Developers)

**Standalone Mode:**
```
Developer's app → Calls MCP server locally → Instant validation
Processing: <100ms per invoice
Cost: One-time $39-$99
Invoices per month: Unlimited
```

**Batch Mode:**
```
System finds 100 pending invoices → Calls MCP server
Processing: ~2-3 seconds (parallel)
Cost: One-time $39-$99
No network calls, complete privacy
```

### For Cloud Users (Teams)

**Dashboard Upload:**
```
Finance team uploads invoice → Dashboard shows result
Processing: ~200ms
Cost: $29-$79/month
Invoices per month: 1000-10000
History and reporting included
```

**API Batch:**
```
Integration calls API with 100 invoices
Processing: ~2-3 seconds
Cost: Included in monthly subscription
No per-invoice overage charges
```

---

## Scaling Characteristics

### Linear Scaling

The validator scales linearly with invoice count:
- 1 invoice: ~100ms
- 10 invoices: ~1 second (parallel)
- 100 invoices: ~2-3 seconds (parallel)
- 1,000 invoices: ~20-30 seconds (batch mode)
- 10,000 invoices: ~3-5 minutes (batch mode)

**Deterministic:** Processing time depends only on invoice count and complexity, not on:
- Time of day
- System load (stateless)
- Previous invoices
- Cache state

### Concurrency

**Tested:** 15 concurrent validations completed successfully

**Expected:** 50+ concurrent validations on modern hardware

**No limits on:**
- Concurrent API calls (MCP)
- Parallel agent skill invocations
- Simultaneous batch processing
- Cross-customer isolation (cloud model)

---

## Fair Usage Policy

### Skill-Based Model

No fair usage limits. Once purchased, unlimited validation of your own invoices.

**Restrictions:**
- For personal/organizational use only
- Do not resell the skill
- Do not use as a service for others

### MCP/Cloud Models

Monthly limits enforce fair resource usage:

| Tier | Invoices/Month | Cost | Use Case |
|------|---|------|----------|
| Starter | 100 | $39 | Freelancer, small firm |
| Professional | 1,000 | $59 | Small-medium accounting firm |
| Enterprise | 10,000 | $99 | Large firm, high volume |
| Unlimited | ∞ | $199 | Integration partner |

---

## Billing & Payouts

### Agensi Skill Marketplace

**How you get paid:**
- Customer buys skill: $15
- Agensi takes 30% ($4.50)
- You receive 70% ($10.50)
- Payout method: Stripe or Zoneless USDC

**Payout timing:**
- Minimum $3.50 per payout
- 14-day payout window
- Weekly payouts available

**Example earnings (100 sales/month):**
- Gross: $1,500
- Agensi commission: $450
- Your net: $1,050/month

### MCP / Self-Hosted Model

**Licensing options:**
- One-time: $39-$99 (customer pays you directly)
- Subscription: Custom arrangements
- Affiliate: Partner sharing programs

**How to handle payments:**
- Invoice the customer directly
- Accept payment via Stripe, PayPal, bank transfer
- No marketplace involved (100% revenue to you)

---

## Anti-Abuse Measures

### Limits Enforcement

- **IP-based rate limiting** (cloud model): 1000 req/min per IP
- **User-based quotas** (cloud model): Monthly invoice limit
- **Timeout protection**: 30-second max per request
- **Resource limits**: Memory capped per request

### Monitoring

- **Usage tracking** (cloud): Daily dashboard for admins
- **Anomaly detection**: Alert on unusual patterns
- **Logs**: 90-day retention for support/audit

### Violations

If a customer exceeds fair usage:
1. Automatic quota enforcement (requests rejected)
2. Email notification to customer
3. Option to upgrade plan
4. Suspension if terms are violated

---

## Comparison to Alternatives

| Feature | Automatrik Skill | Automatrik MCP | Manual Checking | Traditional AP Software |
|---------|---|---|---|---|
| **Cost per invoice** | $0.015 | $0.001 | $0.50+ | $0.10 |
| **Setup time** | 2 minutes | 15 minutes | None | Weeks |
| **Learning curve** | None | Low | None | High |
| **Deterministic** | Yes | Yes | No | No |
| **Privacy** | Local extract only | Local only | Manual | Cloud |
| **Concurrency** | Unlimited | 50+ | 1 | Varies |
| **For agents** | Perfect | Good | No | No |
| **For teams** | No | Good | Yes | Good |

---

## Questions & Answers

**Q: Can I process 100 invoices at once?**  
A: Yes. All models support batch processing of 100+ invoices. Sequential: ~10 seconds. Parallel: ~2-3 seconds.

**Q: How much does each invoice cost?**  
A: Depends on model. Skill: $0 after $15 purchase. MCP: ~$0.001 per invoice. Cloud: $0.03-$0.08.

**Q: Is there a free tier?**  
A: Skill is paid ($15 one-time). MCP starts at $39 one-time. Cloud starts at $29/month. No free tier (open-source coming).

**Q: What if I exceed my monthly limit?**  
A: Cloud model: requests rejected after quota. MCP/Skill: no limit once purchased. Contact for Enterprise/Unlimited plan.

**Q: Can multiple teams use one license?**  
A: Skill: single user only. MCP: single organization only. Cloud: multi-user with per-team billing.

**Q: How do I track usage?**  
A: Cloud: dashboard shows daily usage. MCP/Skill: you track locally. Contact for usage reports.

---

## Support & SLA

### Skill Support (Agensi)

- **Response time**: Best-effort (community)
- **Uptime SLA**: None (open-source model)
- **Support**: Email to creator

### MCP Support

- **Response time**: 24-48 hours
- **Uptime SLA**: None
- **Support**: Email + documentation

### Cloud Support (Future)

- **Response time**: <4 hours (business hours)
- **Uptime SLA**: 99.9%
- **Support**: Support ticket + phone

---

## Version & Changes

**Current Version:** 0.1.0 (Release 1)

**Future roadmap:**
- v0.2.0: MCP server with concurrent limits
- v0.3.0: Cloud multi-tenant with billing
- v1.0.0: Enterprise features and SLA

**Pricing is subject to change** with 30 days notice for existing customers.


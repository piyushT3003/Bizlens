import React from "react";
import { Link, useNavigate } from "react-router-dom";
import { ExplodedStack } from "@/components/visuals/ExplodedStack";
import { AmbientBackground } from "@/components/ui/Ambient";
import { Button } from "@/components/ui/Button";
import { GlassCard } from "@/components/ui/GlassCard";
import { GlowBorder } from "@/components/ui/GlowBorder";
import {
  Eye,
  ArrowRight,
  ShieldCheck,
  Zap,
  Database,
  BarChart3,
  Sliders,
  CheckCircle2,
  Sparkles,
  HelpCircle,
  TrendingUp,
  GitBranch,
  FileText,
  Lock,
  Layers,
  ChevronRight,
} from "lucide-react";
import { ThemeSwitcher } from "@/components/ui/ThemeSwitcher";

export const HomePage: React.FC = () => {
  const navigate = useNavigate();

  const featureCards = [
    {
      id: "quality",
      title: "Data Quality Copilot",
      desc: "Fixes currency text, date formats, blank and total rows on upload, then scores what is left.",
      icon: Database,
      link: "/product#quality",
    },
    {
      id: "analytics",
      title: "Deterministic Analytics",
      desc: "Revenue, profit, margin and trends computed in DuckDB, each traceable to the query behind it.",
      icon: BarChart3,
      link: "/product#analytics",
    },
    {
      id: "ask",
      title: "Ask BizLens AI",
      desc: "Ask in plain English. Every figure in the answer is checked against the computed data.",
      icon: Sparkles,
      link: "/product#ask",
    },
    {
      id: "whatif",
      title: "What-If Scenario Simulator",
      desc: "Move price, volume or cost and see the effect on revenue and profit before you commit.",
      icon: Sliders,
      link: "/product#whatif",
    },
    {
      id: "decisions",
      title: "Decision Support & Findings",
      desc: "Spikes, drops and outliers found for you, with what drove them and what to do next.",
      icon: TrendingUp,
      link: "/product#decisions",
    },
  ];

  const steps = [
    {
      num: "01",
      title: "Ingest & Profile",
      desc: "Upload CSV, Excel, or Parquet datasets. Magic-byte verification, PII redaction, and semantic role inference run automatically.",
    },
    {
      num: "02",
      title: "Deterministic Compute",
      desc: "DuckDB calculates all aggregate KPIs, variance bridges, and outlier deviations. Numbers are strictly computed in Python/SQL, never invented.",
    },
    {
      num: "03",
      title: "Guardrailed AI Explanation",
      desc: "Google Gemini receives pre-calculated structured facts to write strategic observations, checked by real-time numerical guardrails.",
    },
  ];

  return (
    <div className="min-h-screen text-text-main flex flex-col justify-between relative overflow-hidden">
      <AmbientBackground intensity="strong" />
      {/* Top Public Sticky Navigation Bar */}
      <header className="sticky top-0 z-40 border-b border-transparent chrome-glass hairline-bottom px-6 py-3.5 flex items-center justify-between">
        <Link to="/" className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-xl brand-gem text-white flex items-center justify-center">
            <Eye className="w-5 h-5" />
          </div>
          <span className="font-display font-bold text-lg text-text-main tracking-tight">BizLens</span>
        </Link>

        <nav className="hidden md:flex items-center gap-6 text-sm font-medium text-text-muted">
          <Link to="/product" className="hover:text-text-main transition-colors">Product</Link>
          <Link to="/how-it-works" className="hover:text-text-main transition-colors">How It Works</Link>
          <Link to="/demo" className="hover:text-text-main transition-colors">Demo</Link>
          <Link to="/style-guide" className="hover:text-brand-orange text-xs px-2 py-1 rounded bg-surface-card border border-surface-border">Style Guide</Link>
        </nav>

        <div className="flex items-center gap-3">
          <div className="hidden md:block">
            <ThemeSwitcher />
          </div>
          <Link to="/login" className="text-xs font-semibold text-text-main hover:text-brand-orange px-3 py-1.5">
            Sign In
          </Link>
          <Button variant="primary" size="sm" onClick={() => navigate("/signup")}>
            Get Started
          </Button>
        </div>
      </header>

      {/* Hero Section (Replicating Master Image Panel 2: Intelligence Exchange) */}
      <section className="relative z-10 px-6 pt-14 pb-10 lg:pt-20 lg:pb-16 max-w-7xl mx-auto flex flex-col lg:flex-row items-center justify-between gap-10 w-full min-h-[calc(100vh-64px)]">

        {/* Left Copy */}
        <div className="flex-1 text-center lg:text-left space-y-7 z-10 max-w-xl">
          <h1 className="font-display text-5xl sm:text-6xl lg:text-[4.6rem] font-semibold text-text-main leading-[0.98] hero-title">
            Analytics calculates.
            <br />
            AI explains.
          </h1>

          <p className="text-lg text-text-muted leading-relaxed max-w-[34rem]">
            Drop in a sales file with messy amounts and any date format. BizLens computes every
            figure with DuckDB, Gemini explains what changed, and a guardrail checks each number it
            writes against the data.
          </p>

          <div className="flex flex-wrap items-center justify-center lg:justify-start gap-3 pt-1">
            <Button
              variant="primary"
              size="lg"
              className="whitespace-nowrap"
              onClick={() => navigate("/signup")}
              icon={<ArrowRight className="w-4 h-4" />}
            >
              Get started free
            </Button>
            <Button
              variant="secondary"
              size="lg"
              className="whitespace-nowrap"
              onClick={() => navigate("/demo")}
            >
              Try the live demo
            </Button>
          </div>

          <div className="pt-2 flex flex-wrap items-center justify-center lg:justify-start gap-x-6 gap-y-2 text-sm text-text-muted">
            <span className="flex items-center gap-1.5">
              <CheckCircle2 className="w-4 h-4 text-status-positive" />
              CSV, Excel, JSON and Parquet
            </span>
            <span className="flex items-center gap-1.5">
              <CheckCircle2 className="w-4 h-4 text-status-positive" />
              No made-up numbers
            </span>
          </div>
        </div>

        {/* Right: the pipeline as an exploded 3D stack */}
        <div className="flex-1 w-full max-w-[640px] hidden sm:block">
          <ExplodedStack />
        </div>
      </section>

      {/* Compatibility Badge Strip */}
      <section className="relative z-10 px-6 py-5 border-y border-surface-border/80 bg-surface-card/45 backdrop-blur-xl">
        <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-center gap-6 sm:gap-10 text-xs font-semibold text-text-muted">
          <span className="text-text-main font-semibold">Reads and runs on</span>
          <span className="flex items-center gap-2">
            <FileText className="w-4 h-4 text-brand-orange" /> CSV & TSV
          </span>
          <span className="flex items-center gap-2">
            <Layers className="w-4 h-4 text-brand-orange" /> Microsoft Excel (XLSX, XLS)
          </span>
          <span className="flex items-center gap-2">
            <Database className="w-4 h-4 text-brand-orange" /> Apache Parquet Columnar
          </span>
          <span className="flex items-center gap-2">
            <Sparkles className="w-4 h-4 text-brand-orange" /> Google Gemini GenAI
          </span>
          <span className="flex items-center gap-2">
            <Lock className="w-4 h-4 text-brand-orange" /> AES-128 Key Vault
          </span>
        </div>
      </section>

      {/* Feature Cards Grid (Row of 5 Capabilities) */}
      <section className="relative z-10 px-6 py-16 max-w-7xl mx-auto w-full">
        <div className="text-center max-w-2xl mx-auto mb-10">
          <h2 className="text-3xl sm:text-4xl font-display font-semibold text-text-main">
            Everything between a spreadsheet and a decision
          </h2>
          <p className="text-sm text-text-muted mt-3">
            Clean the file, read the numbers, test a change and send the report, in one place.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-5 gap-4 items-stretch">
          {featureCards.map((feat, fIdx) => {
            const Icon = feat.icon;
            return (
              <GlassCard
                key={feat.id}
                slide="up"
                tilt
                hoverGlow
                stagger={((fIdx % 5) + 1) as any}
                className="p-5 flex flex-col justify-between space-y-3 cursor-pointer group hover:border-brand-orange/60 card-3d h-full min-h-[180px]"
                hoverLift
                onClick={() => navigate(feat.link)}
              >
                <div className="space-y-3">
                  <div className="w-9 h-9 rounded-xl bg-brand-orange/15 border border-brand-orange/30 flex items-center justify-center text-brand-orange group-hover:bg-brand-orange group-hover:text-white transition-colors">
                    <Icon className="w-5 h-5" />
                  </div>
                  <h3 className="text-base font-display font-semibold text-text-main">{feat.title}</h3>
                  <p className="text-[13px] text-text-muted leading-relaxed">{feat.desc}</p>
                </div>
                <div className="pt-2 text-xs font-semibold text-brand-orange flex items-center gap-1 group-hover:translate-x-1 transition-transform">
                  <span>Explore</span>
                  <ChevronRight className="w-3.5 h-3.5" />
                </div>
              </GlassCard>
            );
          })}
        </div>
      </section>

      {/* "How It Works" 3 Steps Section */}
      <section className="relative z-10 px-6 py-16 max-w-7xl mx-auto w-full border-t border-surface-border/70">
        <div className="text-center max-w-2xl mx-auto mb-12">
          <h2 className="text-3xl sm:text-4xl font-display font-semibold text-text-main">
            How BizLens works
          </h2>
          <p className="text-sm text-text-muted mt-3">
            The numbers come from SQL. The words come from AI. Neither does the other's job.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
          {steps.map((s, idx) => (
            <GlassCard
              key={s.num}
              slide="up"
              stagger={((idx + 1) as any)}
              tilt
              hoverGlow
              hoverLift
              className="p-6 space-y-3 card-3d"
            >
              <div className="text-5xl font-display font-semibold step-num">{s.num}</div>
              <h3 className="text-lg font-display font-semibold text-text-main">{s.title}</h3>
              <p className="text-sm text-text-muted leading-relaxed">{s.desc}</p>
            </GlassCard>
          ))}
        </div>
      </section>

      {/* Bottom CTA Banner */}
      <section className="relative z-10 px-6 py-12 max-w-7xl mx-auto w-full">
        <GlowBorder active>
          <GlassCard variant="showcase" tilt hoverGlow className="p-8 sm:p-12 text-center space-y-6 flex flex-col items-center border-0">
            <h2 className="text-3xl sm:text-4xl font-display font-semibold text-text-main max-w-xl">
              Bring a file. Leave with an answer you can defend.
            </h2>
            <div className="flex flex-wrap items-center justify-center gap-4">
              <Button variant="primary" size="lg" onClick={() => navigate("/signup")}>
                Start with demo data
              </Button>
              <Button variant="secondary" size="lg" onClick={() => navigate("/product")}>
                See how it is built
              </Button>
            </div>
          </GlassCard>
        </GlowBorder>
      </section>

      {/* Footer */}
      <footer className="relative z-10 border-t border-surface-border px-6 py-8 text-xs text-text-muted max-w-7xl mx-auto w-full space-y-4">
        <div className="flex flex-col sm:flex-row items-center justify-between gap-4">
          <div className="flex items-center gap-2">
            <div className="w-6 h-6 rounded-lg bg-brand-orange text-white flex items-center justify-center">
              <Eye className="w-3.5 h-3.5" />
            </div>
            <span className="font-bold text-text-main text-sm">BizLens</span>
            <span>Decision intelligence you can check</span>
          </div>
          <div className="flex items-center gap-6">
            <Link to="/product" className="hover:text-text-main">Product</Link>
            <Link to="/how-it-works" className="hover:text-text-main">How It Works</Link>
            <Link to="/demo" className="hover:text-text-main">Live Demo</Link>
            <Link to="/login" className="hover:text-text-main">Sign In</Link>
          </div>
        </div>
        <div className="text-center sm:text-left text-[11px] text-text-muted border-t border-surface-border pt-4 flex flex-col sm:flex-row justify-between items-center gap-2">
          <span>&copy; {new Date().getFullYear()} BizLens. Powered by DuckDB Columnar Engine & Google Gemini API.</span>
          <span>RULES.md Certified: Zero Hallucinated Numbers</span>
        </div>
      </footer>
    </div>
  );
};

import React from "react";
import { Link } from "react-router-dom";
import { Upload, RefreshCw } from "lucide-react";
import { cn } from "@/lib/utils";

interface CryingBotProps {
  /** Why the dataset can't be used here (shown as a list under the headline). */
  reasons?: string[];
  /** Small label above the headline, e.g. the panel name. */
  context?: string;
  /** Show the "Upload another dataset" button (default true). */
  showUpload?: boolean;
  /** Optional extra action, e.g. retry the upload. */
  onRetry?: () => void;
  retryLabel?: string;
  /** Datasets the user can switch to instead. */
  alternatives?: { id: string; name: string }[];
  onSelectAlternative?: (id: string) => void;
  compact?: boolean;
  className?: string;
}

/** The BizLens robot, crying, for datasets that can't be analysed: "Snap! Try another". */
export const CryingBotFace: React.FC<{ size?: number }> = ({ size = 140 }) => (
  <div className="relative select-none" style={{ width: size, height: size * 1.1 }} aria-hidden="true">
    <div className="w-full h-full animate-bot-sob">
      <svg viewBox="0 0 100 110" className="w-full h-full overflow-visible drop-shadow-[0_8px_16px_rgba(255,122,26,0.30)]" fill="none">
        <defs>
          <linearGradient id="cbChassis" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#2A211B" />
            <stop offset="45%" stopColor="#1B140F" />
            <stop offset="100%" stopColor="#0B0806" />
          </linearGradient>
          <linearGradient id="cbTrim" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#FF9E43" />
            <stop offset="50%" stopColor="#FF7A1A" />
            <stop offset="100%" stopColor="#C2410C" />
          </linearGradient>
          <linearGradient id="cbTear" x1="0%" y1="0%" x2="0%" y2="100%">
            <stop offset="0%" stopColor="#B3E5FC" />
            <stop offset="100%" stopColor="#29B6F6" />
          </linearGradient>
        </defs>

        {/* Drooping antenna */}
        <path d="M50 14 C 50 9, 54 6, 59 6" stroke="url(#cbTrim)" strokeWidth="3" strokeLinecap="round" />
        <circle cx="60" cy="6.5" r="3.4" fill="#7A3A12" stroke="#FF7A1A" strokeWidth="1" />

        {/* Ears */}
        <rect x="13" y="26" width="7" height="14" rx="3.5" fill="url(#cbChassis)" stroke="url(#cbTrim)" strokeWidth="1.5" />
        <rect x="80" y="26" width="7" height="14" rx="3.5" fill="url(#cbChassis)" stroke="url(#cbTrim)" strokeWidth="1.5" />

        {/* Head */}
        <rect x="18" y="13" width="64" height="46" rx="20" fill="url(#cbChassis)" stroke="url(#cbTrim)" strokeWidth="1.8" />
        <rect x="24" y="19" width="52" height="34" rx="14" fill="#0A0705" stroke="#3B2A1E" strokeWidth="1.2" />

        {/* Sad eyebrows (inner ends raised) */}
        <path d="M30 30 Q 37 27, 44 25" stroke="#FFB300" strokeWidth="2.2" strokeLinecap="round" />
        <path d="M70 30 Q 63 27, 56 25" stroke="#FFB300" strokeWidth="2.2" strokeLinecap="round" />

        {/* Tightly shut eyes (T_T) */}
        <path d="M32 35 L45 35" stroke="#FFB300" strokeWidth="3" strokeLinecap="round" />
        <path d="M55 35 L68 35" stroke="#FFB300" strokeWidth="3" strokeLinecap="round" />

        {/* Tear streams running down the visor */}
        <rect x="36" y="36.5" width="4.5" height="15" rx="2.25" fill="url(#cbTear)" opacity="0.9" />
        <rect x="59.5" y="36.5" width="4.5" height="15" rx="2.25" fill="url(#cbTear)" opacity="0.9" />

        {/* Wailing mouth */}
        <ellipse cx="50" cy="46" rx="4.2" ry="3.4" fill="#2A0E05" stroke="#FF9E43" strokeWidth="1.6" />

        {/* Falling tear drops */}
        <g>
          <path className="animate-tear-fall" style={{ animationDelay: "0s" }} d="M38.2 50 C 35.8 54, 35.8 56.5, 38.2 57.5 C 40.6 56.5, 40.6 54, 38.2 50 Z" fill="url(#cbTear)" />
          <path className="animate-tear-fall" style={{ animationDelay: "0.7s" }} d="M38.2 50 C 35.8 54, 35.8 56.5, 38.2 57.5 C 40.6 56.5, 40.6 54, 38.2 50 Z" fill="url(#cbTear)" />
          <path className="animate-tear-fall" style={{ animationDelay: "0.35s" }} d="M61.8 50 C 59.4 54, 59.4 56.5, 61.8 57.5 C 64.2 56.5, 64.2 54, 61.8 50 Z" fill="url(#cbTear)" />
          <path className="animate-tear-fall" style={{ animationDelay: "1.05s" }} d="M61.8 50 C 59.4 54, 59.4 56.5, 61.8 57.5 C 64.2 56.5, 64.2 54, 61.8 50 Z" fill="url(#cbTear)" />
        </g>

        {/* Neck + torso */}
        <rect x="44" y="58" width="12" height="4" rx="1.5" fill="#FF7A1A" opacity="0.9" />
        <rect x="29" y="61" width="42" height="30" rx="12" fill="url(#cbChassis)" stroke="url(#cbTrim)" strokeWidth="1.6" />
        {/* Broken-heart chest light */}
        <path d="M50 80 L43 73 C 40 70, 42 66, 46 67 C 48 67.5, 49 69, 50 70 C 51 69, 52 67.5, 54 67 C 58 66, 60 70, 57 73 Z" fill="#7A3A12" stroke="#FF7A1A" strokeWidth="1" />
        <path d="M50 70 L48.5 73.5 L51.5 75 L49.5 79" stroke="#0B0806" strokeWidth="1.2" strokeLinecap="round" />

        {/* Drooping arms */}
        <path d="M30 68 C 23 72, 21 80, 22 88" stroke="url(#cbTrim)" strokeWidth="4" strokeLinecap="round" />
        <path d="M70 68 C 77 72, 79 80, 78 88" stroke="url(#cbTrim)" strokeWidth="4" strokeLinecap="round" />

        {/* Puddle */}
        <ellipse className="animate-puddle" cx="50" cy="104" rx="20" ry="2.6" fill="#29B6F6" opacity="0.35" />
      </svg>
    </div>
  </div>
);

export const CryingBot: React.FC<CryingBotProps> = ({
  reasons = [],
  context,
  showUpload = true,
  onRetry,
  retryLabel = "Try again",
  alternatives = [],
  onSelectAlternative,
  compact = false,
  className,
}) => {
  return (
    <div
      role="alert"
      data-testid="crying-bot"
      className={cn(
        "flex flex-col items-center text-center mx-auto",
        compact ? "gap-3 py-6 max-w-md" : "gap-5 py-14 max-w-xl",
        className
      )}
    >
      <CryingBotFace size={compact ? 96 : 150} />

      <div className="space-y-1.5">
        {context && (
          <div className="text-[10px] font-bold uppercase tracking-[0.18em] text-orange-400/80">{context}</div>
        )}
        <h2 className={cn("font-extrabold text-white", compact ? "text-xl" : "text-3xl")}>Snap! Try another</h2>
        <p className="text-sm text-slate-400">This dataset doesn't work here.</p>
      </div>

      {reasons.length > 0 && (
        <ul className="w-full text-left space-y-1.5 rounded-xl border border-orange-500/20 bg-orange-500/[0.06] px-4 py-3">
          {reasons.map((r, i) => (
            <li key={i} className="text-xs text-slate-300 leading-relaxed flex gap-2">
              <span className="text-orange-400 shrink-0">•</span>
              <span>{r}</span>
            </li>
          ))}
        </ul>
      )}

      <div className="flex flex-wrap items-center justify-center gap-2">
        {showUpload && (
          <Link
            to="/app/upload"
            className="inline-flex items-center gap-2 rounded-lg bg-orange-500 px-4 py-2 text-xs font-bold text-black hover:bg-orange-400 transition-colors"
          >
            <Upload className="w-3.5 h-3.5" /> Upload another dataset
          </Link>
        )}
        {onRetry && (
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex items-center gap-2 rounded-lg border border-white/15 px-4 py-2 text-xs font-bold text-slate-200 hover:bg-white/5 transition-colors"
          >
            <RefreshCw className="w-3.5 h-3.5" /> {retryLabel}
          </button>
        )}
      </div>

      {alternatives.length > 0 && onSelectAlternative && (
        <div className="w-full">
          <div className="text-[10px] uppercase tracking-wider text-slate-500 mb-2">Or switch to a dataset that works here</div>
          <div className="flex flex-wrap justify-center gap-2">
            {alternatives.slice(0, 6).map((d) => (
              <button
                key={d.id}
                type="button"
                onClick={() => onSelectAlternative(d.id)}
                className="rounded-full border border-orange-500/30 px-3 py-1 text-[11px] text-orange-200 hover:bg-orange-500/10 transition-colors"
              >
                {d.name}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};

export default CryingBot;

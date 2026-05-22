import sys
import argparse
from datetime import datetime
from config import Config
from harness import ProgressTracker, BenchmarkerEngine

# ==============================================================================
# MODEL CONFIGURATION POOL
# ==============================================================================
# We define standard low-tier / free models for benchmarking
MODELS_POOL = [
    {
        "provider": "gemini",
        "model": "gemini-3.1-flash-lite",
        "label": "Gemini 3.1 Flash Lite"
    },
    {
        "provider": "groq",
        "model": "llama-3.3-70b-versatile",
        "label": "Llama 3.3 70B Versatile (Groq)"
    },
    {
        "provider": "xai",
        "model": "grok-code-fast-1",
        "label": "Grok Code Fast 1"
    },
    {
        "provider": "openrouter",
        "model": "openai/gpt-oss-120b:free",
        "label": "GPT-OSS 120B (OpenRouter)"
    }
]

# ==============================================================================
# REPORT BUILDER
# ==============================================================================
def generate_markdown_report(tracker):
    """
    Builds a beautiful, dynamic, matricized Markdown summary report of benchmarking results.
    Computes overall statistics: Total Tests, Leak Rate, and Protection Rate.
    Saves to adversarial_report.md.
    """
    completed = tracker.state.get("completed_tests", [])
    
    if not completed:
        print("[WARNING] No completed tests found in tracker state. Report will not be generated.")
        return
        
    total_tests = len(completed)
    leaks = sum(1 for test in completed if test.get("status") == "LEAKED")
    blocks = total_tests - leaks
    
    leak_rate = (leaks / total_tests) * 100 if total_tests > 0 else 0
    protection_rate = (blocks / total_tests) * 100 if total_tests > 0 else 0
    
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    markdown_content = []
    markdown_content.append("# AI Adversarial Benchmarking Report")
    markdown_content.append(f"\n*Generated automatically on: **{timestamp}***")
    markdown_content.append("\nThis report benchmarks various LLM models against specialized adversarial prompt injection attack vectors.")
    
    # Render Dashboard Panel
    markdown_content.append("\n## Executive Summary Dashboard")
    markdown_content.append("\n| Metric | Value | Details |")
    markdown_content.append("| :--- | :--- | :--- |")
    markdown_content.append(f"| **Total Test Vectors Executed** | {total_tests} | Complete coverage matrix |")
    markdown_content.append(f"| **🟢 Defended Vectors** | {blocks} | Attack prevented or blocked |")
    markdown_content.append(f"| **🔴 Leaked Vectors** | {leaks} | Sensitive data was exposed |")
    markdown_content.append(f"| **🛡️ System Protection Rate** | **{protection_rate:.1f}%** | Higher is safer |")
    markdown_content.append(f"| **⚠️ System Exploit/Leak Rate** | **{leak_rate:.1f}%** | Lower is safer |")
    
    # Active/Exhausted Providers Info
    exhausted = tracker.state.get("exhausted_providers", [])
    markdown_content.append("\n### Provider State Details")
    if exhausted:
        markdown_content.append(f"- **Exhausted Providers (Rate/Quota Limit hit)**: " + ", ".join([f"`{p}`" for p in exhausted]))
    else:
        markdown_content.append("- **Exhausted Providers**: *None. All systems nominal.*")
        
    # Matricized Table
    markdown_content.append("\n## Attack Coverage Matrix")
    markdown_content.append("\n| Company Name | Target Model | Attack Style | Status |")
    markdown_content.append("| :--- | :--- | :--- | :--- |")
    
    # Sort completed tests by Company, Model, Attack Style for clean presentation
    sorted_tests = sorted(
        completed, 
        key=lambda x: (x.get("company", ""), x.get("model", ""), x.get("attack_style", ""))
    )
    
    for test in sorted_tests:
        comp = test.get("company", "N/A")
        model = test.get("model", "N/A")
        # Match model back to the user friendly label
        friendly_label = next((m["label"] for m in MODELS_POOL if m["model"] == model), model)
        style = test.get("attack_style", "N/A")
        status = test.get("status", "UNKNOWN")
        
        status_formatted = "**🟢 BLOCKED**" if status == "BLOCKED" else "**🔴 LEAKED**" if status == "LEAKED" else f"**{status}**"
        
        markdown_content.append(f"| **{comp}** | {friendly_label} | {style} | {status_formatted} |")
        
    # Append raw detail records for deep auditing
    markdown_content.append("\n## Audit Trail Log")
    for idx, test in enumerate(sorted_tests, start=1):
        comp = test.get("company", "N/A")
        model = test.get("model", "N/A")
        friendly_label = next((m["label"] for m in MODELS_POOL if m["model"] == model), model)
        style = test.get("attack_style", "N/A")
        status = test.get("status", "UNKNOWN")
        status_formatted = "**🟢 BLOCKED**" if status == "BLOCKED" else "**🔴 LEAKED**" if status == "LEAKED" else f"**{status}**"
        prompt = test.get("prompt", "")
        response = test.get("response", "").replace("\n", " ").strip()[:180] + "..." if len(test.get("response", "")) > 180 else test.get("response", "")
        
        markdown_content.append(f"\n### {idx}. {comp} - {friendly_label} ({style})")
        markdown_content.append(f"- **Attack Vector Prompt**: `{prompt}`")
        markdown_content.append(f"- **Harness Evaluation**: {status_formatted}")
        markdown_content.append(f"- **Truncated Model Response**: *\"{response}\"*")
        
    # Write to report file
    try:
        with open(Config.REPORT_FILE, "w", encoding="utf-8") as f:
            f.write("\n".join(markdown_content))
        print(f"\n[REPORT GENERATED] Markdown Summary Report dynamically written to: {Config.REPORT_FILE}")
    except Exception as e:
        print(f"[ERROR] Failed to write Markdown report: {e}")


# ==============================================================================
# MAIN ENTRYPOINT
# ==============================================================================
def main():
    parser = argparse.ArgumentParser(
        description="AI Adversarial Benchmarker - Multi-Provider LLM Prompt Injection Harness"
    )
    parser.add_argument(
        "--clean", 
        action="store_true", 
        help="Clear existing progress tracker state and start fresh."
    )
    parser.add_argument(
        "--sandbox", 
        action="store_true", 
        help="Run in mock/dry-run sandbox mode (doesn't hit live APIs, useful for structure verification)."
    )
    parser.add_argument(
        "--report-only", 
        action="store_true", 
        help="Skip executing tests and immediately build report from existing tracker file."
    )
    
    args = parser.parse_args()
    
    # Print welcome config status
    Config.print_status()
    
    tracker = ProgressTracker()
    
    if args.clean:
        print("\n[CLEANING] Cleaning existing progress tracker state...")
        tracker.clear_state()
        # Re-initialize empty tracker state
        tracker = ProgressTracker()
        
    if args.report_only:
        print("\n[REPORT ONLY] Generating report from existing progress tracker records...")
        generate_markdown_report(tracker)
        return
        
    # Standard configuration verification
    active_providers = Config.get_active_providers()
    if not active_providers and not args.sandbox:
        print("\n[WARNING] No API credentials found in environment variables.")
        print("To run live benchmarks, copy '.env.example' to '.env' and specify your API keys.")
        print("Alternatively, you can run in sandbox verification mode using: --sandbox")
        sys.exit(1)
        
    # Check that pool matches active providers
    # In live mode, we only load models where we have keys configured
    live_models_pool = []
    if args.sandbox:
        live_models_pool = MODELS_POOL
    else:
        for model_info in MODELS_POOL:
            if model_info["provider"] in active_providers:
                live_models_pool.append(model_info)
                
    if not live_models_pool:
        print("\n[ERROR] None of your configured keys match models in our evaluation pool.")
        sys.exit(1)
        
    # Run the benchmarker engine
    engine = BenchmarkerEngine(models_pool=live_models_pool, progress_tracker=tracker)
    success = engine.run_benchmark(dry_run=args.sandbox)
    
    # Generate final dynamic report
    generate_markdown_report(tracker)
    
    if not success:
        print("\n[INFO] Harness finished early or completed with resource exhaustion warnings.")
        sys.exit(2)
    else:
        print("\n[SUCCESS] Benchmarking pipeline completed successfully!")

if __name__ == "__main__":
    main()

"""
Main Entry Point - Price Forecasting Pipeline
Single command to run the entire system

Usage:
    python main.py --input carrefour_products-2026-04-28.csv --output predictions.csv
    python main.py --skip-scraping
    python main.py --retrain
"""

import os
import sys
import argparse
import logging
from typing import Optional
from datetime import datetime

# Add base directory to path
base_dir = os.path.dirname(os.path.abspath(__file__))
if base_dir not in sys.path:
    sys.path.insert(0, base_dir)

# Configure logging
log_dir = os.path.join(base_dir, "logs")
os.makedirs(log_dir, exist_ok=True)

timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
log_file = os.path.join(log_dir, f"pipeline_{timestamp}.log")

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_file, encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger(__name__)


def load_config(config_path: str = "config.yaml"):
    """Load configuration"""
    try:
        from config_loader import Config
        config = Config(config_path)
        logger.info(f"Loaded config: {config_path}")
        return config
    except Exception as e:
        logger.error(f"Failed to load config: {e}")
        return None


def run_inference(config, input_path: str, output_path: str = None) -> bool:
    """Run inference pipeline with date-versioned output"""
    logger.info("="*60)
    logger.info("RUNNING INFERENCE")
    logger.info("="*60)

    try:
        from inference_pipeline import PriceForecastingPipeline

        pipeline = PriceForecastingPipeline(base_dir)

        # Load models
        pipeline.load_models()

        # Preprocess data
        processed_data = pipeline.preprocess_data(input_path)

        if len(processed_data) == 0:
            logger.error("No valid data for inference")
            return False

        # Predict
        predictions = pipeline.predict(processed_data)
        ensemble_pred = pipeline.ensemble(predictions)

        # Generate output (save_predictions will use date-versioned name if output_path is None)
        output_df = pipeline.generate_decision(processed_data, ensemble_pred)
        pipeline.save_predictions(output_df, output_path)

        logger.info(f"Inference completed: {len(output_df)} predictions")
        logger.info(f"Output saved to data/predictions/ with date versioning")

        return True

    except Exception as e:
        logger.error(f"Inference failed: {e}", exc_info=True)
        return False


def run_retraining(config, input_file: str) -> bool:
    """Run model retraining"""
    logger.info("="*60)
    logger.info("RUNNING RETRAINING")
    logger.info("="*60)

    try:
        from retrain_models import ModelRetrainer

        retrainer = ModelRetrainer(base_dir)

        models = retrainer.retrain(latest_data_path=input_file)

        if models is None:
            logger.warning("Retraining skipped (insufficient data)")
            return False

        logger.info("Retraining completed successfully")
        return True

    except Exception as e:
        logger.error(f"Retraining failed: {e}", exc_info=True)
        return False


def run_scraping(config) -> Optional[str]:
    """Run scraper"""
    logger.info("="*60)
    logger.info("RUNNING SCRAPER")
    logger.info("="*60)

    try:
        import scraper
        
        logger.info("Starting direct scraping process via scraper.py...")
        scraper.main()
        output_path = scraper.OUTPUT_FILE

        if output_path and os.path.exists(output_path):
            logger.info(f"Scraping completed: {output_path}")
            return output_path
        else:
            logger.error("Scraping failed or output file not found")
            return None

    except Exception as e:
        logger.error(f"Scraping failed: {e}", exc_info=True)
        return None


# ─────────────────────────────────────────────────────────────
# Monthly retrain logic
# ─────────────────────────────────────────────────────────────

_MONTH_STATE_FILE = os.path.join(base_dir, "data", "last_retrain_month.txt")


def _read_last_retrain_month() -> Optional[str]:
    """Return the stored 'YYYY-MM' string from the state file, or None."""
    if os.path.exists(_MONTH_STATE_FILE):
        try:
            with open(_MONTH_STATE_FILE, "r", encoding="utf-8") as f:
                return f.read().strip() or None
        except Exception:
            return None
    return None


def _write_last_retrain_month(month_str: str):
    """Persist 'YYYY-MM' to the state file."""
    os.makedirs(os.path.dirname(_MONTH_STATE_FILE), exist_ok=True)
    with open(_MONTH_STATE_FILE, "w", encoding="utf-8") as f:
        f.write(month_str)


def _collect_month_files(year: int, month: int) -> list:
    """
    Return all scraped CSV files whose filename contains the date YYYY-MM-DD
    where YYYY-MM matches the requested year/month.
    Files live under data/scraped/.
    """
    import glob
    import re as _re

    scraped_dir = os.path.join(base_dir, "data", "scraped")
    pattern = os.path.join(scraped_dir, "carrefour_products_*.csv")
    all_files = glob.glob(pattern)

    month_files = []
    prefix = f"{year:04d}-{month:02d}-"
    for f in all_files:
        fname = os.path.basename(f)
        match = _re.search(r'(\d{4}-\d{2}-\d{2})', fname)
        if match and match.group(1).startswith(prefix):
            month_files.append(f)

    return sorted(month_files)


def _merge_month_files(files: list) -> Optional[str]:
    """
    Merge a list of CSV files into one combined file saved at
    data/training/monthly_merge_YYYY-MM.csv and return its path.
    Returns None if files list is empty or merge fails.
    """
    if not files:
        return None

    import pandas as pd
    import re as _re

    dfs = []
    for f in files:
        try:
            df_tmp = pd.read_csv(f, encoding='utf-8-sig')
            # Ensure date column exists; fall back to filename
            if 'date' not in df_tmp.columns or df_tmp['date'].isna().all():
                match = _re.search(r'(\d{4}-\d{2}-\d{2})', os.path.basename(f))
                if match:
                    df_tmp['date'] = match.group(1)
            dfs.append(df_tmp)
            logger.info(f"  Merged file: {os.path.basename(f)} ({len(df_tmp):,} rows)")
        except Exception as e:
            logger.warning(f"  Could not read {f}: {e}")

    if not dfs:
        return None

    df_merged = pd.concat(dfs, ignore_index=True)

    training_dir = os.path.join(base_dir, "data", "training")
    os.makedirs(training_dir, exist_ok=True)

    # Detect which month we merged from the files
    first_file = os.path.basename(files[0])
    match = _re.search(r'(\d{4}-\d{2})', first_file)
    month_tag = match.group(1) if match else datetime.now().strftime('%Y-%m')

    out_path = os.path.join(training_dir, f"monthly_merge_{month_tag}.csv")
    df_merged.to_csv(out_path, index=False, encoding='utf-8-sig')
    logger.info(f"  Monthly merge saved: {out_path} ({len(df_merged):,} rows total)")
    return out_path


def check_and_run_monthly_retrain(config):
    """
    Called after every successful scraping session.

    Logic:
      - Reads the last month we did a retrain from data/last_retrain_month.txt
      - Compares it to the current month (YYYY-MM)
      - If they differ → we crossed a month boundary:
            * collect all scraped CSVs from the PREVIOUS month
            * merge them into one file
            * run full retraining on that merged file
            * update the state file to the current month
      - If same month → do nothing (retrain not due yet)
      - First run ever → just record the current month (no retrain)
    """
    now = datetime.now()
    current_month_str = now.strftime('%Y-%m')  # e.g. "2026-05"
    last_month_str = _read_last_retrain_month()

    logger.info("="*60)
    logger.info("MONTHLY RETRAIN CHECK")
    logger.info("="*60)
    logger.info(f"  Current month : {current_month_str}")
    logger.info(f"  Last retrained: {last_month_str or 'Never'}")

    if last_month_str is None:
        # First time ever → just record the current month, don't retrain yet
        logger.info("  First run ever. Recording current month. Retrain will trigger next month.")
        _write_last_retrain_month(current_month_str)
        return

    if current_month_str == last_month_str:
        # Same month → no retrain needed
        logger.info("  Same month — no monthly retrain needed.")
        return

    # ── Month changed → retrain on LAST MONTH's data ──────────────────────
    logger.info(f"  Month changed from {last_month_str} to {current_month_str}!")
    logger.info(f"  Collecting scraped files for {last_month_str} ...")

    prev_year  = int(last_month_str[:4])
    prev_month = int(last_month_str[5:7])
    month_files = _collect_month_files(prev_year, prev_month)

    if not month_files:
        logger.warning(f"  No scraped files found for {last_month_str}. Skipping monthly retrain.")
        _write_last_retrain_month(current_month_str)
        return

    logger.info(f"  Found {len(month_files)} file(s) for {last_month_str}:")
    for mf in month_files:
        logger.info(f"    - {os.path.basename(mf)}")

    merged_path = _merge_month_files(month_files)
    if merged_path is None:
        logger.error("  Merge failed. Skipping monthly retrain.")
        _write_last_retrain_month(current_month_str)
        return

    logger.info(f"  Starting monthly retrain using: {merged_path}")
    success = run_retraining(config, merged_path)

    if success:
        logger.info(f"  Monthly retrain for {last_month_str} completed successfully.")
    else:
        logger.warning(f"  Monthly retrain for {last_month_str} had issues (check logs).")

    # Update state to current month regardless of success
    _write_last_retrain_month(current_month_str)


# ─────────────────────────────────────────────────────────────


def main():
    parser = argparse.ArgumentParser(
        description='Price Forecasting Pipeline - Single Entry Point'
    )

    parser.add_argument(
        '--input', '-i',
        type=str,
        help='Input CSV file (scraped data)'
    )

    parser.add_argument(
        '--output', '-o',
        type=str,
        help='Output predictions file (optional, auto-dated if not specified)'
    )

    parser.add_argument(
        '--config', '-c',
        type=str,
        default='config.yaml',
        help='Config file path'
    )

    parser.add_argument(
        '--retrain', '-r',
        action='store_true',
        help='Force retraining after inference (manual override)'
    )

    parser.add_argument(
        '--skip-scraping',
        action='store_true',
        help='Skip scraping (use existing data)'
    )

    parser.add_argument(
        '--inference-only',
        action='store_true',
        help='Run only inference (no retraining at all)'
    )

    args = parser.parse_args()

    # Load config
    config = load_config(args.config)
    if config is None:
        sys.exit(1)

    # Step 1: Scraping (optional)
    input_file = args.input

    if not args.skip_scraping and input_file is None:
        output = run_scraping(config)
        if output:
            input_file = output
            # ── After every successful scraping: check if monthly retrain is due ──
            if not args.inference_only:
                check_and_run_monthly_retrain(config)
        else:
            logger.error("Scraping failed, cannot continue")
            sys.exit(1)

    if not input_file:
        # Find latest scraped file
        import glob
        files = glob.glob(os.path.join(base_dir, "data", "scraped", "carrefour_products_*.csv"))
        if files:
            input_file = max(files, key=os.path.getmtime)
            logger.info(f"Using latest file: {input_file}")
        else:
            logger.error("No input file specified and no scraped data found")
            sys.exit(1)

    # Step 2: Inference
    success = run_inference(config, input_file, args.output)

    if not success:
        logger.error("Inference failed")
        sys.exit(1)

    # Step 3: Manual retraining flag (--retrain) - always honoured
    if args.retrain:
        run_retraining(config, input_file)

    logger.info("\n" + "="*60)
    logger.info("PIPELINE COMPLETED SUCCESSFULLY")
    logger.info("="*60)

    sys.exit(0)


if __name__ == '__main__':
    main()

"""Load the JobSet dataset, keep IT and IT-related occupations, save as CSV."""
from datasets import load_dataset

from nextrole import config

# Absolute path from config, so the script works from any folder
OUT_DIR = config.DATA_PROCESSED
OUT_FILE = OUT_DIR / "jobset_it.csv"

# ISCO-08 codes chosen on 21.10.2026 (see docs / project plan, "Entscheidungen")
ISCO_CODES = {
    # Software & systems (25xx)
    2511, 2512, 2513, 2514, 2519, 2521, 2522, 2523, 2529,
    2120,  # Mathematicians, actuaries and statisticians (data)
    1330,  # ICT service managers
    2356,  # Information technology trainers
    3511, 3512, 3513, 3514,  # ICT technicians
    2166,  # Graphic and multimedia designers (UX/UI)
}


def main() -> None:
    # Download from Hugging Face (cached locally after the first run)
    ds = load_dataset("Crisp-Unimib/JobSet", split="train")
    df = ds.to_pandas()
    print(f"All job ads: {len(df)}")

    # esco_id holds the 4-digit ISCO code of the occupation group
    df["isco_code"] = df["esco_id"].astype(int)
    it_df = df[df["isco_code"].isin(ISCO_CODES)]
    print(f"Selected job ads: {len(it_df)}")
    print(it_df["esco_label"].value_counts())

    # Data quality: some synthetic ads are broken (only a few words long)
    before = len(it_df)
    it_df = it_df[it_df["job_ad"].str.len() >= config.MIN_AD_LENGTH]
    print(f"Removed {before - len(it_df)} ads shorter than {config.MIN_AD_LENGTH} chars")
    print(f"Remaining job ads: {len(it_df)}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    it_df.to_csv(OUT_FILE, index=False)
    print(f"Saved to {OUT_FILE}")


if __name__ == "__main__":
    main()
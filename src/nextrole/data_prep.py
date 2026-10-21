"""Load the JobSet dataset, keep only IT occupations, save as CSV."""
from pathlib import Path

from datasets import load_dataset

OUT_DIR = Path("data/processed")
OUT_FILE = OUT_DIR / "jobset_it.csv"

# ISCO sub-major groups: 25 = ICT professionals, 35 = ICT technicians
IT_GROUPS = {25, 35}


def main() -> None:
    # Download from Hugging Face (cached locally after the first run)
    ds = load_dataset("Crisp-Unimib/JobSet", split="train")
    df = ds.to_pandas()
    print(f"All job ads: {len(df)}")

    # esco_id is a 4-digit ISCO code, e.g. 2512 -> first two digits = 25
    df["isco_group"] = df["esco_id"].astype(int) // 100
    it_df = df[df["isco_group"].isin(IT_GROUPS)]
    print(f"IT job ads: {len(it_df)}")
    print(it_df["esco_label"].value_counts())

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    it_df.to_csv(OUT_FILE, index=False)
    print(f"Saved to {OUT_FILE}")


if __name__ == "__main__":
    main()
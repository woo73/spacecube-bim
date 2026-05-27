from io import BytesIO
import pandas as pd
from config.settings import TARGET_COLUMNS


def reorder_and_clean(df_boq: pd.DataFrame) -> pd.DataFrame:
    existing_cols = [c for c in TARGET_COLUMNS if c in df_boq.columns]
    df_out = df_boq[existing_cols].copy()

    for col in TARGET_COLUMNS:
        if col not in df_out.columns:
            df_out[col] = ''

    df_out = df_out[TARGET_COLUMNS]

    return df_out


def to_excel_bytes(df_boq: pd.DataFrame) -> BytesIO:
    df_final = reorder_and_clean(df_boq)
    output = BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df_final.to_excel(writer, index=False, sheet_name='工程量清单')
    output.seek(0)
    return output

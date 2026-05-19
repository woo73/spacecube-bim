# core/validator.py
import pandas as pd
from config.settings import REQUIRED_SOURCE_COLUMNS

def validate_source_data(df: pd.DataFrame) -> tuple[bool, str]:
    """
    校验上传的 BIM 源数据是否包含必填列。
    返回: (是否通过, 错误提示信息)
    """
    if not REQUIRED_SOURCE_COLUMNS:
        return True, "校验通过（暂未配置必填项）"
        
    missing_cols = [col for col in REQUIRED_SOURCE_COLUMNS if col not in df.columns]
    
    if missing_cols:
        error_msg = f"数据校验失败：缺失必填字段 [ {', '.join(missing_cols)} ]。请检查源文件。"
        return False, error_msg
        
    return True, "校验通过"

# core/validator.py
import pandas as pd
from config.settings import REQUIRED_SOURCE_COLUMNS

def load_and_merge_sheets(uploaded_file, file_extension: str) -> pd.DataFrame:
    """
    读取上传的文件，若是Excel则读取所有Sheet并执行宽表合并。
    同时添加数据血缘追踪字段：[源Sheet名称]
    """
    if file_extension in ['xlsx', 'xls']:
        # sheet_name=None 表示读取所有的 sheet，返回一个字典 {sheet_name: dataframe}
        sheets_dict = pd.read_excel(uploaded_file, sheet_name=None)
        
        df_list = []
        for sheet_name, df_sheet in sheets_dict.items():
            # 注入血缘追踪字段
            df_sheet['[源Sheet名称]'] = sheet_name
            df_list.append(df_sheet)
            
        # 垂直合并所有 sheet，取表头并集，缺失值自动填 NaN
        df_raw = pd.concat(df_list, ignore_index=True)
    elif file_extension == 'csv':
        df_raw = pd.read_csv(uploaded_file)
        df_raw['[源Sheet名称]'] = 'CSV源文件'
    else:
        raise ValueError("不支持的文件格式")
        
    return df_raw

def validate_and_clean_data(df: pd.DataFrame) -> tuple[bool, str, pd.DataFrame]:
    """
    校验源数据是否包含必填列，并对算量数值列进行空值(NaN)填0的容错处理。
    返回: (是否通过, 错误提示信息, 清洗后的DataFrame)
    """
    # 1. 校验必填项
    if REQUIRED_SOURCE_COLUMNS:
        missing_cols = [col for col in REQUIRED_SOURCE_COLUMNS if col not in df.columns]
        if missing_cols:
            error_msg = f"数据校验失败：缺失全局必填公共属性 [ {', '.join(missing_cols)} ]。请检查源文件。"
            return False, error_msg, df
            
    # 2. 算量字段容错填充 (将可能的数值列 NaN 替换为 0)
    # 这里我们采用一个启发式的做法：尝试将列名中包含“面积”、“个数”、“体积”、“长度”的列填 0
    numeric_keywords = ['面积', '个数', '数量', '体积', '长度']
    cols_to_fill = [col for col in df.columns if any(kw in str(col) for kw in numeric_keywords)]
    
    for col in cols_to_fill:
        # 将 NaN 替换为 0
        df[col] = df[col].fillna(0)
        
    return True, "校验与清洗完成", df

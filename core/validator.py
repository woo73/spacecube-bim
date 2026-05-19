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

def validate_and_clean_data(df: pd.DataFrame) -> tuple[bool, list, pd.DataFrame]:
    """
    校验源数据是否包含必填列，并对算量数值列进行空值(NaN)填0的容错处理。
    返回: (是否继续执行, 警告信息列表, 清洗后的DataFrame)
    """
    warnings = []
    
    # 1. 弱校验必填项 (不阻断流程)
    if REQUIRED_SOURCE_COLUMNS:
        # 找出哪些必填列在整个大表中完全不存在
        missing_cols = [col for col in REQUIRED_SOURCE_COLUMNS if col not in df.columns]
        if missing_cols:
            warnings.append(f"⚠️ 警告：整个文件中缺失推荐字段 [ {', '.join(missing_cols)} ]，这可能会导致部分算量规则无法匹配。")
            
        # 找出哪些 Sheet 缺失了已有的必填列
        # 即使大表有这个列，但某些 Sheet 可能全为空 (NaN)
        for col in REQUIRED_SOURCE_COLUMNS:
            if col in df.columns:
                # 检查每个 sheet 中该列是否全部为 NaN
                sheets_missing_col = df[df[col].isna()].groupby('[源Sheet名称]').size()
                sheets_total = df.groupby('[源Sheet名称]').size()
                
                # 如果某个 sheet 中该列的 NaN 数量等于该 sheet 的总行数，说明该 sheet 原本就没有这个字段
                problematic_sheets = []
                for sheet in sheets_total.index:
                    if sheet in sheets_missing_col and sheets_missing_col[sheet] == sheets_total[sheet]:
                        problematic_sheets.append(sheet)
                        
                if problematic_sheets:
                    warnings.append(f"⚠️ 提示：字段 [{col}] 在以下构件表(Sheet)中缺失：{', '.join(problematic_sheets)}")
            
    # 2. 算量字段容错填充 (将可能的数值列 NaN 替换为 0)
    numeric_keywords = ['面积', '个数', '数量', '体积', '长度']
    cols_to_fill = [col for col in df.columns if any(kw in str(col) for kw in numeric_keywords)]
    
    for col in cols_to_fill:
        # 将 NaN 替换为 0
        df[col] = df[col].fillna(0)
        
    return True, warnings, df

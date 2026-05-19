import streamlit as st
import pandas as pd
from core.validator import load_and_merge_sheets, validate_and_clean_data

def main():
    # 配置页面基本信息
    st.set_page_config(
        page_title="SpaceCube BIM算量中台", 
        page_icon="🧊", 
        layout="wide"
    )
    
    # 页面标题
    st.title("🧊 SpaceCube BIM算量中台")
    st.markdown("---")
    
    st.header("1. 上传 BIM 构件明细表")
    st.info("💡 请上传从 Revit 导出的 Excel (支持多Sheet) 或 CSV 构件明细表。")
    
    # 文件上传组件
    uploaded_file = st.file_uploader("选择文件", type=['xlsx', 'xls', 'csv'])
    
    if uploaded_file is not None:
        try:
            file_extension = uploaded_file.name.split('.')[-1].lower()
            
            # 显示加载动画
            with st.spinner('正在全盘读取并合并所有Sheet数据，请稍候...'):
                # 1. 读取并合并多Sheet
                df_raw = load_and_merge_sheets(uploaded_file, file_extension)
            
            # 2. 数据校验与清洗（容错补0）
            is_valid, warnings, df_clean = validate_and_clean_data(df_raw)
            
            if not is_valid:
                st.error("数据处理发生严重错误，已中止。")
                return
                
            st.success(f"✅ 文件上传、多Sheet合并及解析成功！共读取到 {len(df_clean)} 条构件数据。")
            
            # 展示警告信息（不阻断流程）
            if warnings:
                with st.expander("👀 查看数据缺失提示 (点击展开)"):
                    for w in warnings:
                        st.warning(w)
            
            # 展示数据预览
            st.subheader("📊 源数据预览 (已合并宽表)")
            
            # 提供按源Sheet过滤查看的功能
            sheet_names = df_clean['[源Sheet名称]'].unique().tolist()
            selected_sheet = st.selectbox("过滤查看指定构件类 (Sheet)：", ["全部 (All)"] + sheet_names)
            
            if selected_sheet == "全部 (All)":
                df_display = df_clean
            else:
                df_display = df_clean[df_clean['[源Sheet名称]'] == selected_sheet]
                
            # 修复无法横向滚动的问题：使用 st.dataframe 且不强制限制列宽，让表格自然溢出并产生滚动条
            st.dataframe(df_display.head(100))
            
            # 分隔线
            st.markdown("---")
            st.header("2. 生成工程量清单")
            st.warning("🚧 算量规则引擎正在开发中...下一步我们将在这里实现一键生成标准清单的功能。")
            
        except Exception as e:
            st.error(f"❌ 处理文件时发生错误: {str(e)}")

if __name__ == "__main__":
    main()

import streamlit as st
import pandas as pd
from core.validator import validate_source_data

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
    st.info("💡 请上传从 Revit 导出的 Excel 或 CSV 构件明细表。")
    
    # 文件上传组件
    uploaded_file = st.file_uploader("选择文件", type=['xlsx', 'xls', 'csv'])
    
    if uploaded_file is not None:
        try:
            file_extension = uploaded_file.name.split('.')[-1].lower()
            
            # 显示加载动画
            with st.spinner('正在读取与解析数据，请稍候...'):
                if file_extension in ['xlsx', 'xls']:
                    df_raw = pd.read_excel(uploaded_file)
                elif file_extension == 'csv':
                    df_raw = pd.read_csv(uploaded_file)
                else:
                    st.error("不支持的文件格式！")
                    return
            
            # 数据读取成功，进行校验
            is_valid, msg = validate_source_data(df_raw)
            
            if not is_valid:
                st.error(msg)
                return
                
            st.success(f"✅ 文件上传并解析成功！共读取到 {len(df_raw)} 条构件数据。")
            
            # 展示数据预览
            st.subheader("📊 源数据预览 (前 100 条)")
            st.dataframe(df_raw.head(100), use_container_width=True)
            
            # 分隔线
            st.markdown("---")
            st.header("2. 生成工程量清单")
            st.warning("🚧 算量规则引擎正在开发中...下一步我们将在这里实现一键生成标准清单的功能。")
            
        except Exception as e:
            st.error(f"❌ 读取文件时发生错误: {str(e)}")

if __name__ == "__main__":
    main()

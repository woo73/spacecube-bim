import streamlit as st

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
    
    # Hello World 提示信息
    st.success("🎉 Hello World! 环境搭建成功，欢迎来到您的专属 BIM 算量中台！")
    
    # 占位说明
    st.info("👈 下一步，我们将在这里开发【BIM构件清单上传】功能，并在下方展示解析后的表格数据。")

if __name__ == "__main__":
    main()

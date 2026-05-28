import streamlit as st
import pandas as pd
import numpy as np
from core.validator import load_and_merge_sheets, validate_and_clean_data
from core.rule_engine import aggregate_bim_components, join_tables, generate_boq_dataframe
from core.exporter import to_excel_bytes


def read_uploaded_file(uploaded_file):
    if uploaded_file is None:
        return None
    if uploaded_file.name.endswith(('.xlsx', '.xls')):
        return pd.read_excel(uploaded_file)
    else:
        return pd.read_csv(uploaded_file)


def highlight_conflicts(df_boq: pd.DataFrame, df_joined: pd.DataFrame) -> pd.io.formats.style.Styler:

    empty_detail = df_boq['清单详细描述'].fillna('').astype(str).str.strip() == ''
    has_material_practice = df_joined.get('材料做法', pd.Series('', index=df_joined.index)).fillna('').astype(str).str.strip() != ''
    unmatched_method = empty_detail & has_material_practice

    rule_fields = ['测算明细（工程）', '测算明细（材料）', '物资分类', '物资品牌',
                   '产品名称', '关键字', '专业分类', '科目']
    any_rule_empty = pd.Series(False, index=df_boq.index)
    for fld in rule_fields:
        if fld in df_boq.columns:
            any_rule_empty = any_rule_empty | (df_boq[fld].fillna('').astype(str).str.strip() == '')
    has_method_name = df_joined.get('做法名称', pd.Series('', index=df_joined.index)).fillna('').astype(str).str.strip() != ''
    unmatched_rule = any_rule_empty & has_method_name

    def apply_style(row):
        styles = [''] * len(row)
        row_idx = row.name

        if unmatched_method.get(row_idx, False):
            detail_idx = df_boq.columns.get_loc('清单详细描述')
            styles[detail_idx] = 'background-color: #FF6B6B; color: white; font-weight: bold'

        if unmatched_rule.get(row_idx, False):
            for fld in rule_fields:
                if fld in df_boq.columns:
                    idx = df_boq.columns.get_loc(fld)
                    styles[idx] = 'background-color: #FFD93D; color: #333'

        return styles

    styled = df_boq.style.apply(apply_style, axis=1)
    return styled


def main():
    st.set_page_config(
        page_title="SpaceCube BIM算量中台",
        page_icon="🧊",
        layout="wide"
    )

    st.title("🧊 SpaceCube BIM算量中台")
    st.markdown("---")

    col1, col2 = st.columns(2)

    with col1:
        st.subheader("📐 表A: BIM构件明细表")
        bim_file = st.file_uploader(
            "上传 Revit 导出的构件明细表 (Excel多Sheet / CSV)",
            type=['xlsx', 'xls', 'csv'],
            key='bim'
        )
        if bim_file:
            with st.expander("🔍 预览 BIM 构件明细表", expanded=False):
                bim_ext = bim_file.name.split('.')[-1].lower()
                df_bim_preview = load_and_merge_sheets(bim_file, bim_ext)
                st.caption(f"共 {len(df_bim_preview)} 条记录  |  列数: {len(df_bim_preview.columns)}  |  列名: {', '.join(df_bim_preview.columns.tolist())}")
                st.dataframe(df_bim_preview.head(200))

    with col2:
        st.subheader("📦 表B: 材料表")
        material_file = st.file_uploader(
            "上传材料基础主数据",
            type=['xlsx', 'xls', 'csv'],
            key='material'
        )
        if material_file:
            with st.expander("🔍 预览 材料表", expanded=False):
                df_mat_preview = read_uploaded_file(material_file)
                st.caption(f"共 {len(df_mat_preview)} 条记录  |  列数: {len(df_mat_preview.columns)}  |  列名: {', '.join(df_mat_preview.columns.tolist())}")
                st.dataframe(df_mat_preview.head(200))

    col3, col4 = st.columns(2)

    with col3:
        st.subheader("🔧 表C: 材料做法表")
        method_file = st.file_uploader(
            "上传分层做法字典",
            type=['xlsx', 'xls', 'csv'],
            key='method'
        )
        if method_file:
            with st.expander("🔍 预览 材料做法表", expanded=False):
                df_method_preview = read_uploaded_file(method_file)
                st.caption(f"共 {len(df_method_preview)} 条记录  |  列数: {len(df_method_preview.columns)}  |  列名: {', '.join(df_method_preview.columns.tolist())}")
                st.dataframe(df_method_preview.head(200))

    with col4:
        st.subheader("🏷️ 表D: 做法分类规则表 (可选)")
        rule_file = st.file_uploader(
            "上传编码/科目/品牌分类规则",
            type=['xlsx', 'xls', 'csv'],
            key='rule'
        )
        if rule_file:
            with st.expander("🔍 预览 做法分类规则表", expanded=False):
                df_rule_preview = read_uploaded_file(rule_file)
                st.caption(f"共 {len(df_rule_preview)} 条记录  |  列数: {len(df_rule_preview.columns)}  |  列名: {', '.join(df_rule_preview.columns.tolist())}")
                st.dataframe(df_rule_preview.head(200))

    st.markdown("---")

    required_uploaded = all([bim_file, material_file, method_file])
    if not required_uploaded:
        missing = []
        if not bim_file:
            missing.append("BIM构件明细表")
        if not material_file:
            missing.append("材料表")
        if not method_file:
            missing.append("材料做法表")
        st.info(f"📋 请上传全部必传源表。当前缺失: {', '.join(missing)}")
        return

    if st.button("🚀 一键生成工程量清单", type="primary", use_container_width=True):
        with st.spinner("正在读取上传文件，请稍候..."):
            bim_ext = bim_file.name.split('.')[-1].lower()
            df_bim_raw = load_and_merge_sheets(bim_file, bim_ext)
            is_valid, warnings, df_bim = validate_and_clean_data(df_bim_raw)

            if not is_valid:
                st.error("数据处理发生严重错误，已中止。")
                return

            df_material = read_uploaded_file(material_file)
            df_method = read_uploaded_file(method_file)
            df_rule = read_uploaded_file(rule_file) if rule_file else pd.DataFrame()

        with st.spinner("正在执行算量聚合与四表联动映射..."):
            df_agg, quantity_cols = aggregate_bim_components(df_bim)
            df_joined = join_tables(df_agg, df_material, df_method, df_rule)
            df_boq = generate_boq_dataframe(df_joined, quantity_cols)

        st.success(f"✅ 工程量清单生成完毕！共生成 {len(df_boq)} 条清单项。")

        if warnings:
            with st.expander("👀 查看数据校验提示 (点击展开)"):
                for w in warnings:
                    st.warning(w)

        unmatched = df_joined[df_joined['做法名称'].isna() & (df_joined['材料做法'].notna())]
        if len(unmatched) > 0:
            unique_unmatched = unmatched['材料做法'].dropna().unique()
            st.warning(f"⚠️ 有 {len(unique_unmatched)} 个材料做法在材料做法表中未找到匹配，清单详细描述将留空。")

        unmatched_rule = df_joined[df_joined.get('测算明细（工程）', pd.Series(dtype=object)).isna() & (df_joined['做法名称'].notna())]
        if len(unmatched_rule) > 0 and not df_rule.empty:
            unique_rule_unmatched = unmatched_rule['做法名称'].dropna().unique()
            if len(unique_rule_unmatched) > 0:
                st.warning(f"⚠️ 有 {len(unique_rule_unmatched)} 个做法在分类规则表中未找到匹配，部分分类字段将留空。")

        st.subheader("📊 工程量清单预览")
        st.caption(
            "色块说明：🔴 红色高亮 = 材料做法表未匹配（清单详细描述缺失）  |  "
            "🟡 黄色高亮 = 分类规则表未匹配（测算明细/科目等缺失）"
        )

        styled_boq = highlight_conflicts(df_boq, df_joined)
        st.dataframe(styled_boq, use_container_width=True)

        excel_bytes = to_excel_bytes(df_boq)
        st.download_button(
            label="📥 下载工程量清单 (Excel)",
            data=excel_bytes,
            file_name="工程量清单.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True
        )


if __name__ == "__main__":
    main()

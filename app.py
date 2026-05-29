import streamlit as st
import pandas as pd
from core.validator import load_and_merge_sheets, validate_and_clean_data
from core.rule_engine import (
    aggregate_bim_components, join_tables, generate_boq_dataframe,
    build_hierarchy_keys, get_candidates_after_filter, filter_by_hierarchy,
    get_components_for_row, _find_room_column
)
from core.exporter import to_excel_bytes


def read_uploaded_file(uploaded_file):
    if uploaded_file is None:
        return None
    if uploaded_file.name.endswith(('.xlsx', '.xls')):
        return pd.read_excel(uploaded_file)
    else:
        return pd.read_csv(uploaded_file)


def highlight_conflicts(df_boq: pd.DataFrame, df_joined: pd.DataFrame):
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
            styles[df_boq.columns.get_loc('清单详细描述')] = 'background-color: #FF6B6B; color: white; font-weight: bold'
        if unmatched_rule.get(row_idx, False):
            for fld in rule_fields:
                if fld in df_boq.columns:
                    styles[df_boq.columns.get_loc(fld)] = 'background-color: #FFD93D; color: #333'
        return styles

    return df_boq.style.apply(apply_style, axis=1)


def show_hierarchy_browser(df_boq, df_bim):
    buildings, levels, units, rooms = build_hierarchy_keys(df_boq)
    room_col_name = _find_room_column(df_boq) or '所属房间名称'

    col1, col2, col3, col4 = st.columns(4)

    if 'h_building' not in st.session_state:
        st.session_state['h_building'] = ['全部']
    if 'h_level' not in st.session_state:
        st.session_state['h_level'] = ['全部']
    if 'h_unit' not in st.session_state:
        st.session_state['h_unit'] = ['全部']
    if 'h_room' not in st.session_state:
        st.session_state['h_room'] = ['全部']

    with col1:
        sel_building = st.multiselect("🏢 楼栋", buildings, default=['全部'], key='h_building')
    with col2:
        level_candidates, _, _ = get_candidates_after_filter(df_boq, sel_building, None, None)
        levels_from = level_candidates if level_candidates else ['全部']
        cur_level = st.session_state.get('h_level', ['全部'])
        if cur_level and '全部' not in cur_level and cur_level[0] not in levels_from:
            st.session_state['h_level'] = ['全部']
        sel_level = st.multiselect("📏 楼层", levels_from, key='h_level')
    with col3:
        _, unit_candidates, _ = get_candidates_after_filter(df_boq, sel_building, sel_level, None)
        units_from = unit_candidates if unit_candidates else ['全部']
        cur_unit = st.session_state.get('h_unit', ['全部'])
        if cur_unit and '全部' not in cur_unit and cur_unit[0] not in units_from:
            st.session_state['h_unit'] = ['全部']
        sel_unit = st.multiselect("🚪 户号", units_from, key='h_unit')
    with col4:
        _, _, room_candidates = get_candidates_after_filter(df_boq, sel_building, sel_level, sel_unit)
        rooms_from = room_candidates if room_candidates else ['全部']
        cur_room = st.session_state.get('h_room', ['全部'])
        if cur_room and '全部' not in cur_room and cur_room[0] not in rooms_from:
            st.session_state['h_room'] = ['全部']
        sel_room = st.multiselect("🛁 房间", rooms_from, key='h_room')

    df_filtered = filter_by_hierarchy(df_boq, sel_building, sel_level, sel_unit, sel_room)
    total_price = df_filtered['价格'].sum()

    st.caption(f"📋 {len(df_filtered)} 条清单项  |  💰 合计 ¥{total_price:,.2f}")

    header_cols = st.columns([1.2, 1, 1, 1, 6])
    header_cols[0].markdown("**清单名称**")
    header_cols[1].markdown("**工程量**")
    header_cols[2].markdown("**单价**")
    header_cols[3].markdown("**价格**")
    header_cols[4].markdown("**构件**")

    for _, row in df_filtered.iterrows():
        cols = st.columns([1.2, 1, 1, 1, 6])
        cols[0].write(row.get('清单名称', ''))
        cols[1].write(f"{row.get('工程量', '')} {row.get('单位', '')}")
        cols[2].write(f"¥{row.get('综合单价', 0):,.2f}")
        cols[3].write(f"¥{row.get('价格', 0):,.2f}")
        with cols[4]:
            with st.expander("明细"):
                components = get_components_for_row(df_bim, row, room_col_name)
                if len(components) > 0:
                    comp_cols = ['族名称', '类型名称']
                    if room_col_name in components.columns:
                        comp_cols.append(room_col_name)
                    qty_cols = [c for c in components.columns if any(kw in str(c) for kw in ['面积', '个数', '体积', '长度'])]
                    comp_cols.extend(qty_cols)
                    comp_cols = [c for c in comp_cols if c in components.columns]
                    st.dataframe(components[comp_cols], use_container_width=True, hide_index=True)
                    st.caption(f"共 {len(components)} 个构件")
                else:
                    st.caption("未找到原始构件数据")


def main():
    st.set_page_config(page_title="SpaceCube BIM算量中台", page_icon="🧊", layout="wide")

    st.markdown("""
    <style>
    /* ---- Precision Engineering Theme ---- */
    @import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;600&family=Inter:wght@300;400;500;600;700&display=swap');

    html, body, [class*="css"] {
        font-family: 'Inter', -apple-system, sans-serif;
    }
    h1, h2, h3, h4 { font-weight: 600; letter-spacing: -0.02em; }
    h1 { font-size: 1.75rem !important; color: #38BDF8 !important; }
    h2 { font-size: 1.25rem !important; color: #E2E8F0 !important; border-bottom: 1px solid #334155; padding-bottom: 0.5rem; margin-bottom: 1rem; }
    h3 { font-size: 1.05rem !important; color: #94A3B8 !important; }

    /* Upload zone cards */
    [data-testid="stFileUploader"] {
        border: 2px dashed #334155 !important;
        border-radius: 12px !important;
        padding: 1.5rem !important;
        background: rgba(30, 41, 59, 0.5) !important;
        transition: border-color 0.3s ease, background 0.3s ease;
    }
    [data-testid="stFileUploader"]:hover {
        border-color: #38BDF8 !important;
        background: rgba(30, 41, 59, 0.8) !important;
    }

    /* Primary button */
    .stButton > button {
        background: linear-gradient(135deg, #38BDF8 0%, #0EA5E9 100%) !important;
        color: #0F172A !important;
        border: none !important;
        border-radius: 10px !important;
        padding: 0.7rem 2rem !important;
        font-weight: 600 !important;
        font-size: 1rem !important;
        letter-spacing: 0.01em;
        transition: transform 0.15s ease, box-shadow 0.15s ease;
        box-shadow: 0 0 20px rgba(56, 189, 248, 0.25);
    }
    .stButton > button:hover {
        transform: translateY(-1px);
        box-shadow: 0 4px 30px rgba(56, 189, 248, 0.45);
    }
    .stButton > button:active { transform: translateY(0); }

    /* Download button - amber accent */
    .stDownloadButton > button {
        background: transparent !important;
        border: 1.5px solid #F59E0B !important;
        color: #F59E0B !important;
        border-radius: 10px !important;
        padding: 0.6rem 2rem !important;
        font-weight: 600 !important;
        transition: background 0.2s ease, box-shadow 0.2s ease;
    }
    .stDownloadButton > button:hover {
        background: rgba(245, 158, 11, 0.12) !important;
        box-shadow: 0 0 24px rgba(245, 158, 11, 0.25);
    }

    /* Expander styling */
    [data-testid="stExpander"] {
        border: 1px solid #334155 !important;
        border-radius: 8px !important;
        background: rgba(30, 41, 59, 0.4) !important;
    }

    /* Success / info / warning boxes */
    [data-baseweb="notification"] {
        border-radius: 8px !important;
        border-left: 3px solid !important;
    }

    /* Dataframe tables */
    [data-testid="stDataFrame"] {
        border: 1px solid #334155 !important;
        border-radius: 8px !important;
        overflow: hidden;
    }

    /* Divider elegance */
    hr {
        border-color: #1E293B !important;
        margin: 1.5rem 0 !important;
    }

    /* Multiselect tags */
    [data-baseweb="tag"] {
        background: #1E3A5F !important;
        border-radius: 6px !important;
        font-weight: 500;
        font-size: 0.8rem;
    }

    /* Metric numbers use monospace */
    .st-emotion-cache-1wmy9hl, .st-emotion-cache-1xarl3l {
        font-family: 'JetBrains Mono', 'Cascadia Code', monospace;
    }

    /* Scrollbar */
    ::-webkit-scrollbar { width: 6px; height: 6px; }
    ::-webkit-scrollbar-track { background: #0F172A; }
    ::-webkit-scrollbar-thumb { background: #334155; border-radius: 3px; }
    ::-webkit-scrollbar-thumb:hover { background: #475569; }

    /* Hierarchy fixed container */
    .hierarchy-scroll {
        max-height: 65vh; overflow-y: auto;
        border: 1px solid #334155; border-radius: 10px;
        padding: 1rem 1.2rem; background: rgba(15, 23, 42, 0.6);
    }
    </style>
    """, unsafe_allow_html=True)

    st.title("SpaceCube BIM 算量中台")
    st.caption("Precision Engineering · Blueprint Studio · v1.0 MVP")
    st.markdown("---")

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("#### ◈ 表 A · BIM 构件明细表")
        bim_file = st.file_uploader("上传 Revit 导出的构件明细表 (Excel 多 Sheet / CSV)", type=['xlsx', 'xls', 'csv'], key='bim')
        if bim_file:
            with st.expander("🔍 预览 BIM 构件明细表", expanded=False):
                bim_ext = bim_file.name.split('.')[-1].lower()
                df_bim_preview = load_and_merge_sheets(bim_file, bim_ext)
                st.caption(f"共 {len(df_bim_preview)} 条  |  列数: {len(df_bim_preview.columns)}  |  列名: {', '.join(df_bim_preview.columns.tolist())}")
                st.dataframe(df_bim_preview.head(200))
    with col2:
        st.markdown("#### ◈ 表 B · 材料表")
        material_file = st.file_uploader("上传材料基础主数据", type=['xlsx', 'xls', 'csv'], key='material')
        if material_file:
            with st.expander("🔍 预览 材料表", expanded=False):
                df_mat_preview = read_uploaded_file(material_file)
                st.caption(f"共 {len(df_mat_preview)} 条  |  列名: {', '.join(df_mat_preview.columns.tolist())}")
                st.dataframe(df_mat_preview.head(200))

    col3, col4 = st.columns(2)
    with col3:
        st.markdown("#### ◈ 表 C · 材料做法表")
        method_file = st.file_uploader("上传分层做法字典", type=['xlsx', 'xls', 'csv'], key='method')
        if method_file:
            with st.expander("🔍 预览 材料做法表", expanded=False):
                df_method_preview = read_uploaded_file(method_file)
                st.caption(f"共 {len(df_method_preview)} 条  |  列名: {', '.join(df_method_preview.columns.tolist())}")
                st.dataframe(df_method_preview.head(200))
    with col4:
        st.markdown("#### ◈ 表 D · 做法分类规则表")
        rule_file = st.file_uploader("编码/科目/品牌分类 (选传)", type=['xlsx', 'xls', 'csv'], key='rule')
        if rule_file:
            with st.expander("🔍 预览 做法分类规则表", expanded=False):
                df_rule_preview = read_uploaded_file(rule_file)
                st.caption(f"共 {len(df_rule_preview)} 条  |  列名: {', '.join(df_rule_preview.columns.tolist())}")
                st.dataframe(df_rule_preview.head(200))

    st.markdown("---")

    required_uploaded = all([bim_file, material_file, method_file])
    if not required_uploaded:
        missing = []
        if not bim_file: missing.append("BIM 构件明细表")
        if not material_file: missing.append("材料表")
        if not method_file: missing.append("材料做法表")
        st.info(f"上传全部必传源表以启用算量引擎。当前缺失: {', '.join(missing)}")
        return

    if st.button("🚀 一键生成工程量清单", type="primary", use_container_width=True):
        with st.spinner("正在读取并处理数据，请稍候..."):
            bim_ext = bim_file.name.split('.')[-1].lower()
            df_bim_raw = load_and_merge_sheets(bim_file, bim_ext)
            is_valid, warnings, df_bim_clean = validate_and_clean_data(df_bim_raw)
            if not is_valid:
                st.error("数据处理发生严重错误，已中止。")
                return

            df_material = read_uploaded_file(material_file)
            df_method = read_uploaded_file(method_file)
            df_rule = read_uploaded_file(rule_file) if rule_file else pd.DataFrame()

            df_agg, quantity_cols = aggregate_bim_components(df_bim_clean)
            df_joined = join_tables(df_agg, df_material, df_method, df_rule)
            df_boq = generate_boq_dataframe(df_joined, quantity_cols)

            st.session_state['df_boq'] = df_boq
            st.session_state['df_bim_clean'] = df_bim_clean
            st.session_state['df_joined'] = df_joined
            st.session_state['warnings'] = warnings
            st.session_state['df_rule'] = df_rule
            for k in ['h_building', 'h_level', 'h_unit', 'h_room']:
                st.session_state[k] = ['全部']

    if 'df_boq' in st.session_state and 'df_bim_clean' in st.session_state:
        df_boq = st.session_state['df_boq']
        df_bim_clean = st.session_state['df_bim_clean']
        df_joined = st.session_state['df_joined']
        warnings = st.session_state['warnings']
        df_rule = st.session_state['df_rule']

        st.success(f"✅ 已生成 {len(df_boq)} 条清单项，覆盖 {df_boq['楼栋'].nunique() if '楼栋' in df_boq.columns else 0} 栋 / {df_boq['标高'].nunique() if '标高' in df_boq.columns else 0} 层 / {df_boq['户号'].nunique() if '户号' in df_boq.columns else 0} 户")

        if warnings:
            with st.expander("👀 查看数据校验提示 (点击展开)"):
                for w in warnings:
                    st.warning(w)

        st.markdown("---")
        st.markdown("### 📊 分层汇总浏览")
        st.caption("按楼栋 → 楼层 → 户 → 房间逐级筛选，可同时多选")

        st.markdown('<div class="hierarchy-scroll">', unsafe_allow_html=True)
        show_hierarchy_browser(df_boq, df_bim_clean)
        st.markdown('</div>', unsafe_allow_html=True)

        st.markdown("---")
        st.markdown("### 📄 平表视图")
        st.caption("完整 25 列 · 冲突高亮 · Excel 导出")

        unmatched = df_joined[df_joined['做法名称'].isna() & (df_joined['材料做法'].notna())]
        if len(unmatched) > 0:
            st.warning(f"⚠️ 有 {len(unmatched['材料做法'].dropna().unique())} 个材料做法在材料做法表中未找到匹配。")

        unmatched_rule = df_joined[df_joined.get('测算明细（工程）', pd.Series(dtype=object)).isna() & df_joined['做法名称'].notna()]
        if len(unmatched_rule) > 0 and not df_rule.empty:
            st.warning(f"⚠️ 有 {len(unmatched_rule['做法名称'].dropna().unique())} 个做法在分类规则表中未找到匹配。")

        st.caption("🔴 红色 = 材料做法未匹配  |  🟡 黄色 = 分类规则未匹配")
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

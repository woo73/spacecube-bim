# BIM算量中台 - 系统架构设计文档 (Architecture Design)

## 1. 架构设计原则
基于“零代码基础用户个人自用”的业务上下文，本系统的架构设计遵循以下原则：
*   **极简部署**：摒弃前后端分离的复杂微服务架构，采用纯Python单体架构，免去数据库安装与配置。
*   **高内聚低耦合**：界面展示（UI）、核心逻辑（Rule Engine）、配置文件（Config）严格分离。即便未来算量规则发生变更，也不需要修改界面层代码。
*   **高性能数据处理**：依托底层 C 语言编写的 Pandas 引擎，保障十万级数据聚合的秒级响应。

## 2. 技术栈选型 (Tech Stack)
*   **核心语言**：`Python 3.9+`
*   **数据处理引擎**：`Pandas`（业内最成熟的数据清洗、聚合与透视分析框架）。
*   **UI/前端框架**：`Streamlit`（无需HTML/JS，通过Python脚本直接渲染现代化响应式Web页面，自带文件上传与数据展示组件）。
*   **Excel读写库**：`openpyxl` (处理.xlsx文件的依赖)。

## 3. 系统逻辑架构 (Logical Architecture)

系统采用典型的三层架构设计：

```mermaid
graph TD
    %% 展示层
    subgraph UI Layer (Streamlit)
        A1[BIM构件明细表] -->|Upload 1| B(Web交互界面)
        A2[材料表] -->|Upload 2| B
        A3[材料做法表] -->|Upload 3| B
        A4[做法分类规则表] -->|Upload 4| B
        B -->|Download| C[标准工程量清单]
    end
    
    %% 核心处理层
    subgraph Core Processing Layer (Pandas)
        D[Validator: 数据校验与清洗]
        E[Rule Engine: 分流、聚合、四表联动匹配]
        F[Exporter: 字段组装与格式化]
        
        B -.->|BIM Data| D
        B -.->|Mat / Method / Rule Data| E
        D -->|Valid BIM Data| E
        E -->|Aggregated & Joined Data| F
        F -.->|Result DataFrame| B
    end
    
    %% 配置与数据层
    subgraph Configuration Layer
        G[(settings.py: 全局表头/字段定义)]
        
        G -.-> F
    end
```

## 4. 目录结构设计 (Directory Structure)

建立清晰的工程目录，确保代码职责单一：

```text
SpaceCube/
│
├── app.py                 # 【展示层】主入口文件，负责Streamlit页面的渲染与交互逻辑。
├── requirements.txt       # 【依赖管理】列出系统运行所需的Python包。
│
├── core/                  # 【处理层】算量中台的“大脑”
│   ├── __init__.py
│   ├── validator.py       # 负责拦截格式错误、校验必填字段（如所属房间、族名称）。
│   ├── rule_engine.py     # 负责实现按条件分组(GroupBy)、面积/个数求和、核心字段的拼接与计算。
│   └── exporter.py        # 负责按照22个标准字段对DataFrame进行重排、重命名，并转换为Excel流。
│
├── config/                # 【配置层】业务规则字典
│   ├── __init__.py
│   ├── settings.py        # 定义标准输出的22个列名列表。
│   └── mappings.py        # 存放诸如“哪些关键字属于面积类算量”、“编码与科目的映射关系”等静态字典。
│
└── data/                  # 【数据层】(可选)
    ├── sample/            # 存放测试用的示例BIM清单。
    └── output/            # 存放系统生成的日志或临时结果。
```

## 5. 数据流设计详述 (Data Flow Details)
1. **输入阶段**：用户通过 `app.py` 依次上传四个文件：
    *   **BIM构件明细表**：对于多Sheet的Excel文件，使用 `pd.read_excel(sheet_name=None)` 读取所有Sheet构成的字典。通过 `pd.concat(..., ignore_index=True)` 执行 Outer Join 合并。
    *   **材料表**：读取为 DataFrame (`df_material`)。
    *   **材料做法表**：读取为 DataFrame (`df_method`)。
    *   **做法分类规则表**：读取为 DataFrame (`df_rule`)。
2. **校验与清洗阶段**：
    *   `validator.py` 检查 `df_raw` 是否包含配置文件 `settings.py` 中定义的全局公共必填项 `REQUIRED_SOURCE_COLUMNS`（包含外键 `材料做法`）。
    *   针对数值计算列（面积、个数等），使用 `fillna(0)` 进行空值替换，防止异构表头导致的算量错误。
3. **引擎处理（四表联动）**：
    *   `rule_engine.py` 接收验证后的 df_raw、df_material、df_method 及 df_rule。
    *   **聚合**：使用 `df.groupby().agg()` 对相应的主键（包含 `材料做法`）进行聚合求和。
    *   **四表联动匹配 (Join)**：
        1. 通过 `pd.merge()`，将聚合后的 BIM 表与 `df_method` 基于 `材料做法` == `做法名称` 进行 Left Join。
         2. 基于 `材料编号` 字段 Left Join `df_material`。
         3. 基于 `做法名称` 字段 Left Join `df_rule`。
     *   **降级取值**：按 `04_Data_Schemas.md` 3.4 章节定义的优先级。
     *   **字段映射**：按 `04_Data_Schemas.md` 第三章定义。清单名称 = `材料做法` + `"于"` + `所属房间名称`。
4. **输出阶段**：`exporter.py` 选取指定的22列，使用 `to_excel()` 转换为内存中的 BytesIO 流，交由 `app.py` 的下载按钮提供给用户。
5. **交互展示阶段**：分层汇总浏览区采用 Streamlit 原生固定高度容器渲染；筛选条件保持级联多选，清单行用固定列宽布局展示，其中“构件明细”列使用可展开的列表式明细，而不是将所有构件拼成单个文本单元格。构件追溯不直接依赖输出展示列反查，而是依赖引擎在生成清单时一并保留的隐藏追溯键（楼栋、标高、户号、房间、族名称、材料做法）回查原始 BIM 数据；这些内部追溯键不进入平铺表业务展示和导出，仅用于前端联动。

<p align="center">
  <img src="frontend/public/icons/icon-512.png" alt="mAIjong 麥醬 Logo" width="112" height="112">
</p>

<h1 align="center">mAIjong 麥醬</h1>

<p align="center">
  <strong>台灣十六張麻將的線上遊戲、AI 練習場與強化學習研究平台。</strong>
</p>

<p align="center">
  <a href="https://github.com/ShiYu0318/mAIjong/actions/workflows/ci.yml"><img src="https://github.com/ShiYu0318/mAIjong/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI status"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-Apache--2.0-blue?style=flat" alt="Platform license: Apache-2.0"></a>
  <a href="sdk/LICENSE"><img src="https://img.shields.io/badge/SDK-MIT-green?style=flat" alt="SDK license: MIT"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/Python-3.12%2B-3776AB?style=flat&amp;logo=python&amp;logoColor=white" alt="Python 3.12+"></a>
  <a href="frontend/package.json"><img src="https://img.shields.io/badge/Next.js-15-111111?style=flat&amp;logo=nextdotjs&amp;logoColor=white" alt="Next.js 15"></a>
  <a href="#ai-與強化學習"><img src="https://img.shields.io/badge/PyTorch-Reinforcement%20Learning-EE4C2C?style=flat&amp;logo=pytorch&amp;logoColor=white" alt="PyTorch reinforcement learning"></a>
</p>

<p align="center">
  <a href="#快速開始">快速開始</a> ·
  <a href="#遊戲與產品">遊戲功能</a> ·
  <a href="#ai-與強化學習">AI 與 RL</a> ·
  <a href="TRAINING.md">訓練紀錄與模型</a> ·
  <a href="#開發自己的代理程式">Agent SDK</a> ·
  <a href="#部署設定與測試">部署與開發</a>
</p>

和朋友開桌、與不同難度的 AI 對戰，打完看 AI 檢討每一手；也可以用同一套規則引擎訓練代理程式、重播牌局，並用同一副牌公平比較策略。介面以繁體中文為主，提供英文切換。

- **玩**：即時四人對戰、快速配對、觀戰、再來一場，手機橫向也能打
- **學**：局內提示、8 堂課、手牌分析、AI 賽後檢討與個人戰績
- **研究**：C++ 引擎加多 GPU 自我對弈。最新模型 `sp2` 每手比遊戲內的 Lv5 多得 12.3 分，[權重、紀錄與方法都已公開](TRAINING.md)

![麥醬大廳：快速配對、開桌、每日任務與各功能入口](assets/screenshots/home.webp)

> [!NOTE]
> 本專案實作的是**台灣十六張**玩法。台數與特殊規則依程式內的計分設定；不同地區的麻將慣例可能不同。規則依據與各家差異見[規則依據與各地差異](#規則依據與各地差異)。

## 目錄

- [遊戲與產品](#遊戲與產品)
- [操作與裝置支援](#操作與裝置支援)
- [快速開始](#快速開始)
- [規則與系統架構](#規則與系統架構)
- [即時連線與資料流](#即時連線與資料流)
- [AI 與強化學習](#ai-與強化學習)
- [實驗與模型評估](#實驗與模型評估)
- [開發自己的代理程式](#開發自己的代理程式)
- [部署、設定與測試](#部署設定與測試)
- [授權與貢獻](#授權與貢獻)

## 遊戲與產品

### 從開桌到複盤

1. **開始遊戲**：在大廳快速配對，或建立私人房間、分享房間碼；空位可由 AI 補上。房間可設定圈數、每步時間、各座位的 AI 難度，以及各地不同的台數。
2. **看懂牌局**：PixiJS 牌桌呈現四人座位、牌河、牌牆與即時動作。需要時可打開提示、台數表與自動胡、不吃碰、自動摸切；也能用快速短語聊天。斷線時由電腦暫代，回來後接手。
3. **打完接著玩**：結果畫面列出台型與每家的支付，整場結束可以和同一桌再來一場。沒有座位的朋友可以用連結觀戰。
4. **檢討與練習**：AI 逐一比較你的決策，指出最值得檢討的三手；檔案頁統計胡牌率、放槍率、名次與常胡台型。

![實際對局：四人牌桌、牌河、手牌與牌局紀錄](assets/screenshots/table.webp)

| 局內提示：每張牌打出後的向聽與進張 | 本手結果：台型與支付 |
| --- | --- |
| ![局內提示](assets/screenshots/hint.webp) | ![自摸結果與台數明細](assets/screenshots/result.webp) |
| **AI 賽後檢討：準確度與值得檢討的決策** | **個人戰績：胡牌率、名次與常胡台型** |
| ![AI 賽後檢討](assets/screenshots/review.webp) | ![個人戰績](assets/screenshots/profile.webp) |

AI 檢討以規則型 Lv5 為基準，只使用該座位當時看得到的資訊。它是一種意見，不是標準答案。

| 區域 | 能做什麼 |
| --- | --- |
| [大廳](frontend/app/page.tsx) | 快速配對、建立或加入房間、選擇 AI、台數規則與局數 |
| [AI 教練](frontend/app/tutor/page.tsx) | 8 堂課、引導對局、手牌分析、決策問答與台數表 |
| [單人練習](frontend/app/practice/page.tsx) | 55 個情境、速度挑戰與防守練習 |
| [個人檔案](frontend/app/profile/page.tsx) | 等級、戰績、對局紀錄、錄影與檢討入口 |
| [實驗室](frontend/app/lab/page.tsx) | 啟動訓練、查看曲線、策略比較、模擬與錄影探索 |
| [社群 AI](frontend/app/agents/page.tsx) | 上傳代理程式、檢視驗證與競技成績 |
| [排行榜](frontend/app/leaderboard/page.tsx) | 賽季、挑戰與人類／AI 排位 |

| AI 教練 | 手牌分析 |
| --- | --- |
| ![AI 教練：課程、引導對局、手牌分析與決策問答](assets/screenshots/tutor.webp) | ![手牌分析：每張牌打出後的聽牌與進張](assets/screenshots/analyze.webp) |
| **單人練習** | **台數表** |
| ![單人練習：從真實牌局抽出的情境](assets/screenshots/practice.webp) | ![可搜尋的台數表](assets/screenshots/tai.webp) |

教練解說預設採本機模板，也可設定相容的 LLM 服務。網站可安裝為 PWA，並支援鍵盤操作與螢幕閱讀器。

### 遊戲規則的實作範圍

`engine/` 以一手牌為狀態機，處理發牌、補花、摸打、吃碰槓、宣告聽牌、過水、搶槓、胡牌與流局；`engine/score.py` 定義 39 個台型識別項目（`T00`–`T38`）與支付計算。預設計分為底 100 點、每台 50 點，可透過 `ScoringRules` 調整。規則包含莊家與連莊拉莊、花牌、海底及特殊胡牌時機。

引擎的核心介面 `apply_action(state, player, action)` 回傳新狀態與事件，不改動輸入狀態。固定亂數種子配合動作序列可以重播同一手，讓網站、訓練與驗證共用規則。向聽計算使用預先產生的查表資料（`engine/data/`）。

### 規則依據與各地差異

台灣十六張沒有官方統一規則。本專案以神來也麻將公開的規則為基準，沒寫清楚的地方取多份規則一致的說法。台數與神來也台數表一致，並以另一份獨立實作的算台程式交叉比對（`tests/engine/test_score_oracle.py`）。

<details>
<summary>來源、行牌規則對照與規則版本</summary>

2026-12-23 逐條比對的來源：

- [神來也台數表](https://www.gamesofa.com/mj/?op=rule_guide&topic=k)、[神來也規則說明](https://www.gamesofa.com/mj/?op=rule_guide&topic=j)、[神來也麻將教室](https://www.godgame.com.tw/bigad/event_mj_teach/teach05.html)
- [麻將之星規則](https://mahjongstar.waningames.com/Games/Game_Rule)
- [華人麻將競技聯盟賽事規則](https://cml88.com/%E8%B3%BD%E4%BA%8B%E8%A6%8F%E5%89%87/)
- [PTT 16 張台灣麻將規則](https://www.pttweb.cc/bbs/heart/M.1710649783.A.8F3)（流傳已久的完整條文）
- [海底留牌各家比較](https://ala8.net/blog/mahjong-last-tile)、[台數各家差異](https://toolmaple.com/tools/mahjong-tai)

| 規則 | 本專案 | 各家說法 |
| --- | --- | --- |
| 牌牆保留 | 16 張，每槓一次多留 1 張 | 神來也相同；麻將之星與競技聯盟固定 16 張 |
| 上家打出的牌 | 不能明槓 | 神來也、麻將之星相同 |
| 吃碰後 | 不能接著槓；不能打出同一張或同絡牌 | 神來也、麻將之星相同 |
| 明槓補牌 | 不能自摸，補到花再補也一樣 | 各家相同 |
| 剩 3 張以內 | 不能吃、碰、明槓；可以暗槓、加槓 | 神來也、麻將之星相同 |
| 最後一張是花 | 不補，流局 | 各家相同 |
| 多家可胡 | 只有離放槍者最近的一家胡（攔胡） | 台灣規則相同 |
| 宣告聽牌後暗槓 | 聽的牌完全不變才可以 | 神來也可暗槓但不能換牌；麻將之星一律不行 |
| 過水 | 放過之後不能胡也不能自摸，打出或加槓一張非胡的牌才解除 | 協會條文、麻將之星、競技聯盟相同 |
| 過水中暗槓 | 不解除 | 協會條文、麻將之星相同；競技聯盟可以解除 |
| 過水碰 | 輪到自己之前不能再碰 | 麻將之星相同 |
| 地胡 | 閒家第一次摸牌即自摸，不論先前有無吃碰槓 | 神來也與 PTT 條文未限制；麻將之星要求無人吃碰槓 |
| 人胡 | 胡別家打出的第一張牌，且先前無人吃碰槓 | 神來也未寫吃碰槓限制；麻將之星有 |
| 流局 | 莊家連莊，最多連九 | 神來也相同 |

**各地台數**：私人開桌可以選擇台數表，沒列到的項目都和預設相同。快速配對、排位與 AI 訓練固定使用預設。只切換台數，不切換疊加方式。

| 選項 | 和預設不同的台數 | 依據 |
| --- | --- | --- |
| 神來也（預設） | — | 神來也台數表 |
| 南部常見 | 人胡 16、字一色 16 | [一元麻將南北對照](https://www.onedollar.com.tw/%E5%B7%A5%E5%85%B7/%E5%8F%B0%E6%95%B8%E8%A8%88%E7%AE%97%E5%99%A8) |
| 北部常見 | 天胡 16、字一色 16 | 同上 |
| 傳統條文 | 天胡、人胡、字一色、五暗刻 16，清一色 12，四暗刻 6 | PTT 條文 |

尚未支援天聽、地聽 8 台、河底撈魚另計，以及允許有花或字牌將的平胡。

**規則版本**：牌局用「種子＋動作」儲存，規則一改，舊牌局就可能重播不出來。`engine/game.py` 的 `RULESET` 是目前版本，錄影與訓練紀錄會存 `ruleset`；沒有這個欄位的紀錄一律用版本 1 重播。

| 版本 | 內容 |
| --- | --- |
| 1 | 最初的規則 |
| 2 | 宣告聽牌後的暗槓不能改變聽的牌；過水要打出或加槓非胡的牌才解除（原本打任何牌都會解除、加槓不會） |

版本 1 的偏差影響很小，不需要因此重新訓練。在版本 1 下讓四個同等級 AI 自打 3000 手（種子 0–2999）：

| 代理程式 | 出現不合規則的暗槓選項 | 實際選了它 | 放棄胡牌（過水規則才有作用） |
| --- | --- | --- | --- |
| Lv3 規則代理 | 21 手（0.7%） | 2 手（0.07%） | 0 手 |
| Lv5 規則代理（CEM） | 28 手（0.9%） | 0 手 | 0 手 |

- 計分沒有改，獎勵與歷史實驗的分數定義不變。
- 以規則代理牌譜訓練的模型（BC）幾乎沒學到這些動作；PPO／DQN 是自己探索的，沒有逐一重測，但部署時合法遮罩會擋掉不合規則的動作。
- 新舊規則的實驗數據不要直接混在一起比較；`research/` 內比對原始碼雜湊的腳本會照設計拒絕在新引擎上驗證舊資料。

</details>

## 操作與裝置支援

桌面牌桌將四家資訊置於桌框外的四邊中央，保留牌河、手牌、副露與花牌的顯示空間。輪到玩家行動時，資訊區塊與倒數會標示目前狀態；吃、碰、槓、聽與補花以短暫的牌面標記呈現。

手機對局以**橫向遊玩**為主要操作方式。窄螢幕直向進入對局會顯示旋轉提示，轉成橫向後自動顯示牌桌；大廳、課程與排行榜仍可直向瀏覽。這是依螢幕方向顯示的介面提示，瀏覽器不會強制旋轉作業系統畫面。矮螢幕會使用精簡玩家資訊與縮整的操作鈕。

| 操作 | 鍵盤 |
| --- | --- |
| 選擇手牌 | `←`／`→` |
| 打出選牌 | `Enter` |
| 打出並宣告聽牌 | `T` |
| 胡／碰／槓／吃 | `H`／`P`／`K`／`C` |
| 過 | `X` |
| 提示 | `?` |
| 台數表 | `B` |

可操作動作以伺服器回傳的合法動作為準。牌桌另有可供螢幕閱讀器使用的手牌清單與狀態宣告；設定減少動態效果的裝置會停用大部分動畫。PWA 提供安裝與離線頁面，實際多人對局仍需要連線至後端。

![手機橫向對局：四邊玩家資訊與一排手牌](assets/screenshots/table-landscape.webp)

## 快速開始

### 需求

- Python **3.12+**；建議使用 [uv](https://docs.astral.sh/uv/)
- Node.js **20+** 與 pnpm
- 本機開發可使用 SQLite，無須先啟動 PostgreSQL、Redis 或 S3

在專案根目錄執行：

~~~bash
uv sync --extra backend --extra ai
(cd frontend && pnpm install)
./scripts/dev.sh
~~~

開啟 [http://localhost:3000](http://localhost:3000)。後端在 [http://localhost:8000](http://localhost:8000)，健康檢查為 `/healthz`，互動 API 文件為 `/docs`。`scripts/dev.sh` 會啟動兩個服務；若只在本機瀏覽，可設定 `DEV_HOST=127.0.0.1`。

想先用終端機體驗規則引擎：

~~~bash
uv run python -m engine.cli play --seed 1
uv run python -m engine.cli watch --seed 3
~~~

只需後端與遊戲功能時，可安裝 `uv sync --extra backend`；訓練與模型推論需要 `ai` 額外套件。更多環境變數參考 [`.env.example`](.env.example)。

### 分別啟動服務

需要調整埠號、除錯 WebSocket 或開啟多個終端機時，可以分別啟動：

~~~bash
# 終端機一：專案根目錄
uv run --no-sync uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000

# 終端機二
cd frontend
pnpm dev
~~~

後端設定由程序環境變數讀取；`.env.example` 是設定參考。若另存為 `.env`，可使用 `uvicorn --env-file .env` 載入後端環境；前端的公開設定可放在 `frontend/.env.local`。`NEXT_PUBLIC_*` 會進入瀏覽器端程式，應僅放公開連線設定。

### 模型與實驗資料

`data/`、`checkpoints/`、`runs/` 都是本機產物目錄，不納入 Git。沒有任何權重也能遊玩，會使用內建的規則代理。訓練過的模型與逐輪紀錄可以從 [Release](https://github.com/ShiYu0318/mAIjong/releases/tag/models-2026-12-31) 下載，用法見[訓練紀錄](TRAINING.md#下載與使用模型)。

| 路徑 | 內容 | 產生方式 |
| --- | --- | --- |
| `data/bc/` | BC 用對局紀錄 | `scripts/simulate_batch.py --save` |
| `checkpoints/` | PyTorch／SB3 權重與晉升設定 | 各 trainer 與 `ai.training.promote` |
| `runs/<run>/config.json` | 該次訓練參數 | `MetricsLogger` |
| `runs/<run>/metrics.jsonl` | 隨訓練追加的指標 | 各 trainer |
| `data/replays/` | 本機錄影 | 後端對局持久化 |
| `data/agents/` | 社群提交與模型 | 後端提交 API |

## 規則與系統架構

~~~mermaid
flowchart LR
    P["玩家瀏覽器<br/>Next.js / React / PixiJS"] <-->|"HTTP API / WebSocket"| B["FastAPI<br/>房間、教學、競技場、實驗室"]
    B --> E["純 Python 規則引擎<br/>局面、合法動作、台數與支付"]
    B --> A["AI 代理程式<br/>規則／搜尋／神經網路"]
    A --> E
    T["訓練與評估<br/>Gymnasium / PettingZoo"] --> E
    N["大規模自我對弈<br/>C++ 引擎 / 多 GPU PPO"] -->|"模型"| A
    N -.->|"逐手比對"| E
    T --> A
    B --> DB[("SQLite / PostgreSQL")]
    B -. "選用" .-> R[("Redis")]
    B -. "選用" .-> S[("S3 相容儲存")]
    SDK["maijong-sdk"] --> E
    SDK --> B
~~~

| 目錄 | 職責 |
| --- | --- |
| `engine/` | 零執行期依賴的台灣十六張規則、向聽、台數與一手／整場狀態 |
| `ai/` | 特徵、代理程式、RL 環境、模型、訓練與評估 |
| `ai/native/` | C++ 對局引擎與多 GPU 自我對弈訓練 |
| `backend/` | FastAPI、WebSocket 房間、SQLAlchemy／Alembic、提示、錄影與競技場 |
| `frontend/` | Next.js 15、React 19、PixiJS 8、Zustand、Tailwind CSS 4 |
| `sdk/`、`packages/` | 對外代理程式 SDK 與可獨立安裝的規則引擎套件 |
| `scripts/`、`tests/` | 模擬與資料產生工具；引擎、AI、後端、SDK 與端對端測試 |

後端預設可使用 SQLite、程序內任務執行器與本機錄影儲存。需要跨實例房間恢復與發布訂閱時可接 Redis；持久化錄影可接 S3 相容儲存；實驗室背景工作可接 Celery。這些服務的設定入口集中在 [`.env.example`](.env.example) 與 [`docker-compose.yml`](docker-compose.yml)。

### 規則引擎的邊界

`GameState` 表達一手的手牌、副露、牌河、牌牆、莊家、圈風、行動階段與支付結果；`Match` 負責跨手的局數、分數與莊家推進。`get_legal_actions` 決定目前座位可採取的動作，`acting_players` 表達當下需要回應的座位。

~~~mermaid
stateDiagram-v2
    [*] --> DISCARD: 發牌與補花
    DISCARD --> RESPONSE: 打出一張牌
    RESPONSE --> DISCARD: 無人取牌或完成吃碰槓
    DISCARD --> ROB_KONG: 加槓的搶槓視窗
    ROB_KONG --> DISCARD: 無人搶槓
    RESPONSE --> ENDED: 胡牌
    ROB_KONG --> ENDED: 搶槓胡
    DISCARD --> ENDED: 自摸或流局
    ENDED --> [*]
~~~

這張圖是主要階段的概覽；補花與槓後補牌等細節由引擎在決策之間推進。計分先選擇胡牌拆解與台型，再依各支付者和莊家的關係結算；完整判定以 [game.py](engine/game.py)、[score.py](engine/score.py) 與 `tests/engine/` 為準。

## 即時連線與資料流

HTTP API 處理帳號、房間建立、練習、歷史資料與實驗室任務；WebSocket 處理牌局狀態與行動。後端持有權威局面，前端送出動作後仍由引擎驗證，不以畫面上的按鈕作為規則判定依據。

~~~mermaid
sequenceDiagram
    participant C as 瀏覽器
    participant API as FastAPI
    participant R as Room
    participant E as 規則引擎
    C->>API: POST /api/v1/rooms
    C->>API: POST /api/v1/rooms/{id}/join
    API-->>C: 座位與 WebSocket token
    C->>API: WS /ws/game/{id}?token=...
    API->>R: 連線與同步
    R-->>C: JOINED / ROOM_STATE
    C->>API: POST /api/v1/rooms/{id}/start
    R->>E: 建立一手牌
    R-->>C: STATE_UPDATE / ACTION_REQUEST
    C->>R: ACTION
    R->>E: apply_action
    E-->>R: 新局面與事件
    R-->>C: PLAYER_ACTION / STATE_UPDATE
~~~

[Room](backend/ws/hub.py) 管理座位、行動鎖、計時器、AI 任務與下一手流程。傳給玩家的局面經 [view.py](backend/ws/view.py) 遮蔽其他人的暗牌；觀戰也有獨立的公開視角。斷線會經過寬限期才由 AI 接管，重連是否收回控制權依後端重連視窗判斷。

`batch=1` 啟用 WebSocket 批次訊息：同一波事件封裝成 `BATCH`，批次內只保留最後一份完整 `STATE_UPDATE`，其餘動作事件仍依序傳送。前端拆開批次後更新 Zustand；PixiJS 使用 sprite pool 重用牌張物件，DOM 層負責玩家資訊、操作鈕與無障礙內容，兩者共用 `tableLayout` 幾何資料。

### API 導覽

預設前綴是 `/api/v1`；完整 request／response schema 可在啟動後開啟 `/docs`。

| 路由區域 | 用途 |
| --- | --- |
| `/auth`、`/profile`、`/shop` | 訪客與會員、個人進度、任務、外觀 |
| `/rooms` | 建桌、配對、加入與開局 |
| `/games/{id}` | 對局資料、重播、影格、下載與註解 |
| `/tutor`、`/practice` | 課程、分析、問答與練習 |
| `/lab` | 模擬、策略比較、訓練任務與 run 指標 |
| `/agents` | 社群代理提交、驗證與資料 |
| `/leaderboard`、`/seasons`、`/challenges` | 排行、賽季與挑戰 |
| `/healthz`、`/metrics` | 健康檢查與監控，無 API 前綴 |

## AI 與強化學習

![天梯：各模型的 Elo 與信賴區間](assets/training/ladder.png)

目前最強的模型 `sp2` 以 4 張 NVIDIA H200 自我對弈訓練而成。完整的方法、歷程、成績、失敗經驗與模型下載都在 **[訓練紀錄](TRAINING.md)**；這一節說明環境與各訓練工具怎麼用。

**遊戲中的 AI 難度**與**研究用模型**分開管理：

| 難度 | 使用的代理 |
| --- | --- |
| Lv1 初學 | 隨機 |
| Lv2 入門、Lv3 普通 | 不同溫度的規則代理 |
| Lv4 進階 | 有 DQN 權重時載入，否則用規則代理 |
| Lv5 高手 | CEM 調參的規則代理（`cem_v1`） |

`sp2` 已經勝過 Lv5，但還沒有放進網站。Lv5 會優先讀取 `checkpoints/level5.json` 的晉升紀錄，沒有紀錄時使用程式內建的同一組參數。詳見 [代理工廠](ai/agents/__init__.py)。

專案有兩條訓練路線：

| | 一般訓練（`ai/training/`） | 大規模自我對弈（`ai/native/`） |
| --- | --- | --- |
| 引擎 | Python | C++，已和 Python 引擎逐手比對 |
| 硬體 | 一般電腦，CPU 即可 | Linux、NVIDIA GPU 與 `g++` |
| 觀測 | 34 × 14 + 13（與 SDK 共用） | 34 × 45 + 72 |
| 網路 | CNN | Transformer |
| 適合 | 學習、小型實驗、開發社群代理 | 追求棋力 |

以下到「訓練路線」為止說明的是一般訓練使用的環境。

### RL 問題定義

| 項目 | 單一學習座位 `MahjongEnv` |
| --- | --- |
| Episode | 一手牌；其餘三席由指定代理程式行動 |
| Observation | `tiles`：34 種牌 × 14 個通道；`scalars`：13 個局面數值 |
| Action | `Discrete(108)`，包含打牌與吃碰槓聽胡等編碼 |
| 合法性 | `info["legal_mask"]`／`action_masks()`，只在可行動作中選擇 |
| Reward | 依向聽、有效進張、花牌及終局結果計算；訓練預設採 `potential` preset |

`ai/env.py` 提供 Gymnasium API；`ai/marl/pettingzoo_env.py` 則提供四席皆可由代理控制的 PettingZoo AEC 環境，終局依各席支付分數給獎勵。編碼與合法動作遮罩和公開 SDK 共用，方便同一代理在訓練與提交時使用一致輸入。`potential` preset 以牌型品質的前後差與實際支付點數為主，避免只獎勵「進步」而讓策略重複拆牌刷分；`spec` preset 保留原始台數導向設計。細節見 [reward 實作](ai/reward.py)。

~~~mermaid
flowchart LR
    E["規則引擎<br/>新局與合法動作"] --> O["觀測編碼<br/>34×14 + 13"]
    O --> M["合法動作遮罩<br/>108 actions"]
    M --> P["策略／價值網路"]
    P --> D["選擇動作"]
    D --> E
    E --> W["終局支付與 shaping reward"]
    W --> U["PPO / DQN 更新"]
    U --> P
    P --> C["Checkpoint"]
    C --> V["同牌譜配對評估<br/>座位輪替"]
    V --> G["晉升為遊戲代理"]
~~~

### 觀測特徵與資訊限制

[SDK 特徵編碼](sdk/maijong_sdk/features.py) 將觀測轉為 `float32`。34 種牌只含一般牌，花牌資訊由 scalar 與觀測結構表示；對手暗牌不會出現在 SDK 觀測中。

| `tiles` 通道 | 內容 |
| --- | --- |
| 0 | 自己手牌的各牌種數量 |
| 1 | 自己副露出現的牌種 |
| 2 | 自己牌河出現的牌種 |
| 3–5 | 其餘三席牌河，按相對座位排列 |
| 6–8 | 其餘三席公開副露 |
| 9 | 剩餘可摸張數／64，廣播至各牌種 |
| 10 | 尚未在牌河出現的牌種 |
| 11 | 有效進張牌種 |
| 12–13 | 自己門風與圈風 |

13 個 scalar 包含連莊、自己與三名對手分數、總棄牌量、自己花牌台數、是否莊家、向聽，以及四席宣告聽牌旗標。分數除以 1000、向聽除以 8 等縮放方式固定於編碼器，修改特徵時應連同模型與 SDK 相容性一起考量。

伺服器內部 `Agent.act` 為方便引擎整合會取得完整狀態，代理作者仍應遵守可見資訊限制；對外 `BaseAgent.decide` 接收遮蔽後的 `Observation`。神經網路編碼經 SDK 的 `observe`，避免直接把完整狀態輸入模型。

### 108 個動作如何編碼

| ID | 動作 |
| --- | --- |
| 0–33 | 打出指定牌種 |
| 34–67 | 對指定牌種執行槓；實際槓類型依局面判斷 |
| 68 | 碰 |
| 69–71 | 三種吃牌組合 |
| 72 | 胡 |
| 73 | 過 |
| 74–107 | 打出指定牌種並宣告聽牌 |

動作編碼來自 [actions.py](engine/actions.py)。合法遮罩與模型分布必須一起使用：MaskablePPO 透過 `action_masks()` 取得遮罩，自寫策略在輸出分布排除非法動作。Gymnasium 環境對未遮罩的非法採樣會替換為合法動作並給懲罰；公開 SDK 驗證則會將代理回傳非法動作視為失敗。

### 網路結構與學習設計

共用 `MahjongEncoder` 預設使用三層 1D CNN（通道 64 → 128 → 128），沿 34 種牌抽取特徵後投影成 256 維 latent，再與 13 個 scalar 融合。程式另提供四層 Transformer encoder 選項；目前自寫 PPO trainer 使用 CNN 設定。

PPO 的 actor 可用階層式 head：先輸出九類動作，再對打牌、聽牌與槓牌輸出條件牌種分布，最後轉回 108 個動作的 log-probability；critic 估計局面價值。Dueling DQN 則將 state value 與 action advantage 分開建模，訓練器搭配 target network、Double DQN、五步 return 與 prioritized replay。

一般訓練的自我對弈聯盟會保存歷史策略快照；抽到神經網路對手時，70% 從近期快照挑選、30% 從全部快照挑選，另以 `rule_share` 混入規則代理，降低只適應最近一版策略的風險。自寫 PPO 的 `--envs` 是多個環境的 rollout 收集；SB3 路線另外支援多程序環境，兩者的 CPU 利用方式不同。

### 訓練路線

專案提供多種可比較的策略，而非單一模型：

- **Behavior Cloning（BC）**：從規則代理對局建立監督資料，作為策略模型初始權重。
- **Dueling DQN**：經驗回放、Prioritized Experience Replay、N-step target，支援 noisy layers。
- **自寫 PPO**：自我對弈聯盟、規則代理混合對手、value 暖身與對初始策略的 KL 錨定。
- **SB3 MaskablePPO**：`sb3-contrib` 的合法動作遮罩、多程序環境、自我對弈與 BC 暖身。
- **搜尋與規則調參**：規則代理、搜尋代理、rollout Q、CEM 調參與模型投票也納入相同評估框架。
- **大規模自我對弈**：C++ 引擎、Transformer 策略、只在訓練時看得到隱藏資訊的 critic 與多 GPU PPO。

典型流程如下；較大的訓練會使用大量 CPU／記憶體，建議先用小規模參數確認管線：

~~~bash
# 1. 用規則代理產生帶完整動作紀錄的訓練資料
uv run python scripts/simulate_batch.py --agents rule rule rule rule -n 3000 \
  --save data/bc/rule_3k.jsonl.gz

# 2. 行為克隆
uv run python -m ai.training.bc_trainer --data data/bc/rule_3k.jsonl.gz \
  --out checkpoints/bc_v2.pt --epochs 30

# 3. 以 BC 權重啟動 PPO 自我對弈
uv run python -m ai.training.ppo_trainer --init checkpoints/bc_v2.pt \
  --out checkpoints/ppo_latest.pt --updates 300

# 可選：SB3 MaskablePPO 路線
uv run python -m ai.training.sb3_trainer --steps 2000000 --envs 8 \
  --bc-data data/bc/rule_3k.jsonl.gz --run sb3-mine
~~~

多 GPU 自我對弈（4 張 GPU 的例子；共用機器可用 [`ai/native/queue.sh`](ai/native/queue.sh) 排隊）：

~~~bash
uv run torchrun --nproc-per-node 4 -m ai.native.train --run my-run --hours 3
~~~

其他入口：`python -m ai.training.dqn_trainer`、`python -m ai.training.cem_tune`、`python -m ai.training.duplicate`。訓練指標會寫入 `runs/<名稱>/metrics.jsonl`，實驗室可直接讀取；設定 `WANDB_PROJECT` 可同步至 Weights & Biases。PettingZoo 最小迴圈：

~~~python
from ai.marl import env

game = env()
game.reset(seed=0)
for agent in game.agent_iter():
    obs, reward, terminated, truncated, info = game.last()
    action = None if terminated or truncated else int(obs["action_mask"].nonzero()[0][0])
    game.step(action)
~~~

![實驗室：ppo-v8 的訓練紀錄與指標曲線](assets/screenshots/lab.webp)

實驗室顯示的是一般訓練的紀錄；大規模自我對弈的紀錄在 `runs/native/<名稱>/log.jsonl`，目前不會出現在這一頁。

### 訓練控制、硬體與紀錄

BC 與自寫 PPO 提供 `--device auto|cpu|cuda|mps`。`auto` 優先 CUDA，未偵測到時使用 CPU；Apple MPS 需要明確指定 `--device mps`。這不代表每條 trainer 都接受相同 device 參數，執行前可用各模組的 `--help` 查看支援選項。

~~~bash
# 大資料採分塊讀取，限制單次載入手數
uv run python -m ai.training.bc_trainer --data data/bc/rule_3k.jsonl.gz \
  --out checkpoints/bc_chunked.pt --chunk-hands 5000 --device cpu --run bc-chunked

# 自寫 Dueling DQN
uv run python -m ai.training.dqn_trainer --steps 200000 --run dqn-baseline
~~~

`metrics.jsonl` 每筆紀錄含 `step`、`time` 與該 trainer 的指標；不同演算法的 step 單位可能不同。實驗室可顯示評估胡牌率、放槍率、policy／value loss、entropy、KL 等曲線，但只會呈現該 run 實際記錄的欄位。TensorBoard 與 W&B 是選用整合，需要另行安裝對應套件；設定 `WANDB_PROJECT` 本身不會安裝 `wandb`。

[Train workflow](.github/workflows/train.yml) 可手動指定 runner、device、BC 資料手數與 PPO 更新次數，並上傳權重和 runs 作為 artifact。一般 CI 的小型訓練測試用於驗證管線能執行，實際模型強度應另外跑足夠規模的評估。

## 實驗與模型評估

麻將的抽牌運氣與座位差異很大，因此模型比較使用**同副牌輪流坐四席**的配對設計。`ai.ladder` 的每個 block 讓四個代理在同一副牌上打四次；報告以 `lv3 = 1500` 為 Elo 錨點，並以 200 次 bootstrap 估計 95% 信賴區間。`ai.training.duplicate` 可在另外一批未參與搜尋的牌局上複驗候選模型。

~~~bash
uv run python -m ai.ladder play --pool default --blocks 20000 --out runs/ladder/main
uv run python -m ai.ladder report runs/ladder/main

# 換 seed，在新的牌局上做配對比較
uv run python -m ai.training.duplicate ppo:checkpoints/ppo_v7.pt \
  --baseline rule --hands 2000 --seed 123456
~~~

2026-12-31 的天梯（50,000 組、200,000 手，節錄；[全部 25 個代理](TRAINING.md#天梯成績)）：

| 代理 | Elo（95% CI） | 每手相對淨得分（95% CI） | 胡牌率 | 放槍率 |
| --- | ---: | ---: | ---: | ---: |
| `sp2` | 1614（1607–1621） | +41.2（+36.5 到 +45.2） | 28.3% | 13.4% |
| `sp1` | 1603（1595–1610） | +36.1（+31.5 到 +40.5） | 28.2% | 15.8% |
| `cem_v1` | 1593（1586–1600） | +30.6（+26.4 到 +34.3） | 26.5% | 15.6% |
| `ppo_v8` | 1593（1585–1601） | +29.5（+25.7 到 +33.7） | 27.1% | 15.7% |
| `rule` | 1588（1581–1596） | +25.2（+21.2 到 +29.4） | 26.2% | 15.1% |
| `bc_v3` | 1577（1568–1584） | +16.3（+12.1 到 +20.5） | 25.1% | 16.1% |
| `sb3_best` | 1541（1534–1550） | −11.7（−15.9 到 −7.6） | 21.2% | 17.4% |
| `lv3` | 1500（錨點） | −47.9（−51.0 到 −44.2） | 15.1% | 13.3% |
| `random` | 1236（1228–1244） | −171.2（−173.1 到 −169.4） | 0.1% | 27.9% |

`sp2` 另外用沒有參與挑選的牌局確認過：和 Lv5 同牌同座位，每手 +12.3 分（95% CI 11.4 到 13.2）。`cem_v1` 以下的前段模型區間大量重疊，不能僅依名次宣稱誰比較強。

這份天梯取代 2026-10-30 的舊版。舊版在規則代理還會讀到對手暗槓牌種時測得，而且使用版本 1 的規則，數字不能和現在直接比較。

### 如何解讀評估

- **胡牌率**衡量成為贏家的頻率，並未完整包含台數與支付風險。
- **放槍率**是防守指標之一；其他玩家自摸時的支付仍會影響淨得分。
- **每手相對淨得分**由對手池共同擬合並校正對手強度，不能直接當成固定對手下的原始平均得分。
- **Elo**反映這個代理池內的相對強度；錨點與對手池變動時，不能直接拿不同報告的分數跨實驗比較。
- **信賴區間**描述樣本不確定性；區間相近時應增加牌局、換獨立 seed，並保留原始設定。

天梯的每組對局、模型權重與確認評估的原始資料都在 [Release](https://github.com/ShiYu0318/mAIjong/releases/tag/models-2026-12-31)。自行研究時建議保存 Git commit、代理 spec、checkpoint hash、種子、對手池、手數、座位輪替方式與評估輸出。

## 開發自己的代理程式

`maijong-sdk` 定義觀測、合法動作、驗證與打包流程；`sdk/examples/` 有隨機、貪婪與 DQN／PPO 範例。最小代理：

~~~python
from maijong_sdk import Action, BaseAgent, Observation

class MyAgent(BaseAgent):
    def decide(self, obs: Observation, legal_actions: list[Action]) -> Action:
        return legal_actions[0]
~~~

在本倉庫的 `uv` 環境中可以評估並打包：

~~~bash
uv run python -m maijong_sdk.evaluate --agent my_agent.py:MyAgent \
  --opponent greedy --games 200
uv run python -m maijong_sdk.cli pack --agent my_agent.py:MyAgent \
  --name "My Bot v1"
uv run python -m maijong_sdk.cli validate submission.zip
~~~

將 `submission.zip` 上傳至網站的「社群 AI」，通過 10 手驗證後會進入競技場；封裝可包含 `model.pt`，額外需求僅允許 `torch` 與 `numpy`。SDK 可於 `sdk/` 獨立安裝，要求 Python 3.10+，詳見 [SDK 設定](sdk/pyproject.toml)。

### 提交協定與驗證邊界

SDK 的生命週期包含 `on_game_start`、`decide` 與 `on_game_end`。打包後的目錄以 `manifest.json` 指定代理類別，透過逐行 JSON 的 stdin／stdout 協定與執行器交換 `start`、`decide`、`end` 訊息。

~~~mermaid
flowchart LR
    A["撰寫 BaseAgent"] --> B["本機 evaluate"]
    B --> C["pack / validate"]
    C --> D["上傳 submission.zip"]
    D --> E["PENDING"]
    E --> F["10 手合法性與時間驗證"]
    F --> G["ACTIVE：進入競技場"]
    F --> H["REJECTED：修正後重新提交"]
~~~

每次決策上限為 5 秒，執行器會檢查回傳動作是否合法；壓縮檔上限為 200 MB，允許的檔案是 `agent.py`、`manifest.json`、`requirements.txt` 與選用的 `model.pt`。單檔代理應將輔助邏輯放在同一個 `agent.py`，並保持 stdout 供協定使用。

`MAIJONG_SANDBOX=docker` 且 Docker 可用時，驗證器會以無網路、唯讀 submission 掛載與記憶體限制執行代理；否則使用子程序，部分平台可施加資源限制。兩種模式的隔離能力不同，接受外部代理的部署應明確配置 Docker 沙盒。實作見 [validation.py](sdk/maijong_sdk/validation.py)。

## 部署、設定與測試

### Docker Compose

~~~bash
docker compose up -d --build
docker compose build sandbox  # 社群代理程式的隔離執行映像
docker compose down
~~~

Compose 會啟動 PostgreSQL、Redis、SeaweedFS S3、後端與前端；網站為 `localhost:3000`、API 為 `localhost:8000`、S3 為 `localhost:8333`。錄影預簽名連結使用 `S3_PUBLIC_ENDPOINT` 作為瀏覽器可到達的位址。正式部署至少應設定自己的 `SECRET_KEY`、`CORS_ORIGINS` 與儲存端點；完整項目見 [環境變數範例](.env.example)。

前端以鎖定版本的 Fontsource 套件提供 Noto Sans TC 與 LXGW WenKai TC 字型，字型隨建置產物提供。Docker 在依賴安裝完成後，以停用網路的方式執行前端 build，避免建置依賴 Google Fonts 的即時回應。

### 環境變數與服務選擇

| 變數 | 作用 |
| --- | --- |
| `DATABASE_URL` | SQLite 或 PostgreSQL SQLAlchemy URL |
| `SECRET_KEY`、`TOKEN_TTL_HOURS`、`GUEST_TOKEN_TTL_HOURS` | Token 簽章、正式帳號與訪客 token 有效期 |
| `CORS_ORIGINS` | 允許存取 API 的前端來源，以逗號分隔 |
| `NEXT_PUBLIC_API_URL`、`NEXT_PUBLIC_WS_URL` | 瀏覽器連到的 HTTP／WebSocket 端點 |
| `MAIJONG_DATA_DIR`、`REPLAY_DIR` | 應用資料與本機錄影目錄 |
| `REDIS_URL`、`INSTANCE_ID` | 房間快照、pub/sub 與實例識別 |
| `S3_ENDPOINT`、`S3_BUCKET`、`S3_ACCESS_KEY`、`S3_SECRET_KEY` | 後端物件儲存連線 |
| `S3_PUBLIC_ENDPOINT` | 瀏覽器下載預簽名連結使用的端點 |
| `CELERY_BROKER_URL`、`LAB_WORKERS` | 背景任務 broker 與本機 worker 數 |
| `ADMIN_TOKEN`、`ARENA_INTERVAL` | 管理操作保護與競技場排程間隔 |
| `HINT_LLM_PROVIDER`、`HINT_LLM_API_KEY` | 選用的自然語言提示供應者 |
| `METRICS_TOKEN`、`SENTRY_DSN` | 指標存取保護與選用錯誤追蹤 |
| `RATE_LIMIT_AUTH_PER_MIN`、`RATE_LIMIT_API_PER_MIN`、`RATE_LIMIT_WS_PER_SEC` | 認證、一般 API 與 socket 訊息速率限制 |

Compose 內的 `s3` 服務名稱可供容器互通，瀏覽器則需要可公開存取的主機名稱；HTTP 與 WebSocket 都應使用對應的部署端點。前端公開變數會在建置時寫入程式，切換站台位置後應重新建置。

本機快速啟動會建立資料表；正式 schema 升級使用 Alembic：

~~~bash
uv run alembic upgrade head
~~~

目前後端 Docker 啟動指令會先執行 migration。持久化資料庫、錄影與代理提交目錄應保留在 volume 或外部服務；替換容器不等於備份資料。Redis 的跨實例觀戰與房間恢復也不代表任意實例都能接手同一個座位連線，座位仍有房間所屬實例的限制。

### 安全與可觀測性

後端包含 token 驗證、速率限制與代理上傳結構檢查；server log 會遮蔽 WebSocket token。`/metrics` 提供 Prometheus 文字格式，設定 `METRICS_TOKEN` 後需附 Bearer token。Sentry 整合屬選用功能，需要額外安裝套件及設定 DSN。

若部署在反向代理後方，`TRUSTED_PROXY_HEADER` 應與實際代理提供的 client-IP header 一致，且後端只接受該代理的連線，避免客戶端自行偽造來源 IP。

### 驗證

~~~bash
uv run pytest
uv run ruff check .
uv run mypy
(cd frontend && pnpm lint && pnpm typecheck && pnpm e2e)
~~~

測試涵蓋規則與計分、RL 環境與代理、後端房間／安全／錄影、SDK，以及 Playwright 瀏覽器對局。修改規則時，先跑 `tests/engine/`，並確認重播與支付結果一致。

### CI 與開發流程

[CI workflow](.github/workflows/ci.yml) 將驗證分成 Python、前端、端對端與 Docker 四個 job：

| Job | 檢查 |
| --- | --- |
| Python | 安裝全部 extras、Ruff、mypy、pytest 與 coverage 門檻 |
| Frontend | frozen lockfile 安裝、ESLint、TypeScript 與正式 build |
| E2E | 啟動隔離的 API／前端埠，使用 Chromium 執行實際瀏覽器流程 |
| Docker | 三種映像建置、沙盒無網路執行、API 健康檢查與 Compose 啟動 |

[Nightly simulation](.github/workflows/nightly.yml) 與 [SDK 發布](.github/workflows/publish-sdk.yml) 另有獨立 workflow。執行端對端測試前可先以 `pnpm exec playwright install chromium` 安裝瀏覽器；測試設定會自行啟動 8010／3110 埠的服務。

### 常見問題

**能只用規則 AI 遊玩嗎？** 可以。後端與規則代理不要求先完成模型訓練；Lv4／Lv5 會依可用權重與晉升設定選擇代理，缺少神經網路依賴時使用規則路徑。

**為何實驗室沒有歷史曲線？** 乾淨 clone 沒有 `runs/`。先執行 trainer，或下載 Release 的 `training-logs.zip`，把裡面 `runs/` 的內容放進專案的 `runs/`。

**為何手機顯示旋轉提示？** 對局需要橫向容納十六張手牌與四席牌面；提示依 viewport 方向切換，請確認裝置的旋轉鎖定設定。

**API 能連上，牌桌卻一直重連？** 檢查公開 WebSocket URL、反向代理的 WebSocket upgrade、token，以及房間是否由另一個實例持有。HTTPS 頁面也應使用安全的 WebSocket 連線。

**可以和 `sp2` 對打嗎？** 網站的難度選單還沒有它。目前可以在命令列用 `native:checkpoints/native_sp2_it300.pt` 和其他代理比較，見[訓練紀錄](TRAINING.md#下載與使用模型)。

**訓練 loss 降低，模型為何未必變強？** BC loss 衡量模仿資料，RL reward 可能包含 shaping，兩者都不等同於獨立牌局下的支付表現。以固定對手、座位輪替與未見 seed 重新評估，再考慮晉升。

## 授權與貢獻

© 2026 ShiYu Huang（黃士育）與 mAIjong contributors。平台程式碼採 [Apache-2.0](LICENSE)；`sdk/` 採 [MIT](sdk/LICENSE)。第三方依賴與字型授權見 [NOTICE](NOTICE)。

歡迎以 Issue 討論規則差異、模型與可重現的評估結果，或提交 Pull Request。提交平台程式碼的貢獻以 Apache-2.0 授權，`sdk/` 內貢獻以 MIT 授權；貢獻者保留著作權，並授予專案永久、不可撤銷的使用授權。

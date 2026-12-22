# 捷運技術週報 AI 自動產生系統 V2

每週自動搜尋國內外都市軌道新聞，產生繁體中文技術週報（PDF），並以電子郵件寄出。

## 現況

- 已正式上線：每週一 01:17（臺北時間）由 GitHub Actions 從 `main` 自動執行，報告上一個完整的週一至週日。
- 入口：`main.py`（自動化／命令列）與 `streamlit_app.py`（人工操作），共用同一套流程。
- V1 只供參考，不再修改。

## 文件

| 文件 | 內容 |
| --- | --- |
| [docs/維運手冊.md](docs/維運手冊.md) | 部署、排程、設定、寄信與故障處理的唯一依據 |
| [AGENTS.md](AGENTS.md) | 工程治理規則 |
| [docs/ARCHITECTURE_CONTRACT.md](docs/ARCHITECTURE_CONTRACT.md) | 完整的 Domain／Architecture 契約 |

## 離線測試

```bash
python -m pip install -r requirements.txt
```

```bash
python -m pytest -q
```

測試不連網、不寄信、不呼叫 MaiAgent。

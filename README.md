# DevFest Bursa — Tool Using LLM Agents (Google ADK 2.0 Demo)

Bu repo, **DevFest Bursa — Tool Using LLM Agents** sunumundaki **"Business Trip to Istanbul"** senaryosunun **Google ADK 2.0** (Graph-Based `Workflow` + `Agent` + `Context`) ile çalışan sahne demosunu içerir.

## Proje Yapısı

```text
devfest_demo/
├── travel_agent_basic/      # Slayt 26: İlk tool-using single agent
│   ├── __init__.py
│   └── agent.py
├── travel_agent/            # Slayt 17, 18, 27, 28: ADK 2.0 Multi-Agent Hybrid Workflow
│   ├── __init__.py
│   ├── agent.py             # Graph Workflow (Parallel -> Policy -> Retry Loop -> Sequential)
│   ├── policy.py            # Deterministik Python policy reviewer + hava durumu/transfer adımları
│   └── tools.py             # Mock seyahat araçları + HITL/idempotency rezervasyon örneği
├── tests/
│   └── test_travel_workflow.py  # Offline end-to-end ADK 2.0 Runner doğrulaması
├── .env.example
└── requirements.txt
```

## Hızlı Kurulum

```bash
# 1. Sanal ortamı aktifleştir (bu dizinde hazır .venv kurulu)
source .venv/bin/activate

# (Sıfırdan kurulum gerekirse:)
# python3 -m venv .venv && source .venv/bin/activate
# pip install -r requirements.txt

# 2. API anahtarını ekle
cp .env.example travel_agent/.env
cp .env.example travel_agent_basic/.env
# Ardından GOOGLE_API_KEY değerini kendi Gemini API anahtarınla doldur.

# 3. ADK Web UI'ı başlat (üst dizinden!)
adk web
```

Tarayıcıda açılan ADK Development UI'da sol üstteki menüden iki demoyu tek tıkla seçebilirsin:
- `travel_agent_basic` → **Slayt 26** (Tek agent + Python fonksiyonu tool çağrısı)
- `travel_agent` → **Slayt 17 & 27** (Paralel multi-agent + deterministik policy kontrolü + seçici otel retry döngüsü)

---

## Sahne Demo Akışı (5 Dakika)

### Bölüm 1 — Slayt 26 (`travel_agent_basic`)
1. IDE'de `travel_agent_basic/agent.py` dosyasını aç ve şu 3 noktayı göster:
   - `model`, `description`, `instruction` ayrımı
   - `search_hotels` fonksiyonunun **type hint** ve **docstring**'i (otomatik tool schema)
   - `tools=[search_flights, search_hotels]`
2. `adk web` arayüzünde **`travel_agent_basic`** seç ve şu mesajı gönder:
   > Salı gecesi İstanbul'da 4.000 TL'nin altında müsait bir otel bulabilir misin?
3. Trace ekranında **Function Call** JSON'ını ve **Function Response** çıktısını göster.

### Bölüm 2 — Slayt 27 (`travel_agent` — ADK 2.0 Graph Workflow)
1. `adk web` arayüzünde **`travel_agent`** seç ve sunumdaki ana mesajı gönder:
   > Salı sabahı Ankara'dan İstanbul'a gitmek ve çarşamba akşamı dönmek istiyorum. Bir gecelik otel bul. Toplam bütçem 10.000 TL.
2. **Trace & State ekranında gösterilecekler:**
   - **Paralel Çalışma:** `flight_agent` (5.500 TL) ve `hotel_agent` (1. çağrı: `Bosphorus Executive Hotel` — 4.500 TL) eş zamanlı çalışır ve `join_initial_search` düğümünde birleşir.
   - **Neden ilk otel 4.500 TL geldi?** Harici otel API'si şirket politikası filtresi olmadan (`policy_enforced=False`) öne çıkan oteli döndürdü.
   - **Deterministik Policy Review (Slayt 13 & 17):** `review_travel_policy` LLM çağırmadan Python koduyla `4500 > 4000` ihlalini yakalar ve `ctx.route = "retry_hotel"` döner.
   - **Seçici Retry (Slayt 27 kritik vurgu):** İlk ve ikinci `search_hotels` parametrelerini karşılaştır (`policy_enforced=True`, `max_price=4000`, `exclude_hotels=["Bosphorus Executive Hotel"]`) ve **`search_flights` aracının tekrar çağrılmadığını** vurgula!
   - **State (Slayt 18):** Session State sekmesinde `flight_price: 5500`, `hotel_price: 3500`, `total_price: 9000`, `retry_count: 1`, `status: "awaiting_approval"` alanlarını göster.
   - **Sıralı Bağımlılık + HITL (Slayt 17 & 28):** `fetch_weather_step` → `suggest_transfer_step` (yağmurlu hava → M11 Metrosu) çalışır ve son mesaj rezervasyon öncesi kullanıcı onayı ister.

## Offline Testleri Çalıştırma (API Key Gerektirmez)

Sahneye çıkmadan önce akışın sağlamlığını saniyeler içinde doğrulamak için:

```bash
.venv/bin/python -m unittest discover -s tests -v
```

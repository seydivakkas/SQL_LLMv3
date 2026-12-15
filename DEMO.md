# TRSQL yerel demo

Docker Compose v2 ile depo kökünde `docker compose up --build` çalıştır. [Sohbet](http://localhost:5173) ekranında üç örnekten birini seç veya Veri Kaynakları → Şemayı Tara seçeneğini kullan. [API](http://localhost:8000/docs) aynı PostgreSQL veritabanını kullanır. Durdurmak için `docker compose down`.

- `DEMO_SQL=true`: Yalnızca üç hazır soruyu sabit SQL'e eşler. Model çağrısı yoktur. SQL doğrulama, PostgreSQL ve grafik seçimi gerçektir. Diğer sorularda seçim sunar.
- Serbest metin için kökteki yerel `.env` dosyasında `DEMO_SQL=false`, `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY` ayarla ve Compose'u yeniden başlat. Soru, sohbet bağlamı ve şema sağlayıcıya gönderilebilir. Gizli bilgileri repoya ekleme.
- `demo/init.sql` sadece boş veri dizininde çalışır. İki sentetik şirket için 12 aylık satış üretir. İlk şirketin analisti 6 şehir ve 216 satış görür. Kalıcı diskte tarihler ilk kuruluma göredir. Parolalar yalnızca yerel demo içindir; ilk başlatmadan önce `DEMO_ADMIN_PASSWORD` ve URL uyumlu `DEMO_READER_PASSWORD` ile değiştirilebilir.
- Compose yalnızca localhost'a açılır ve `DEV_AUTH=true` ile oturumsuz demo analisti kullanır. Bu yapılandırmayı internete açma veya gerçek müşteri verisine bağlama.
- Compose dışında geliştirme kullanıcısı varsayılan olarak kapalıdır. JWT doğrulaması için `DEV_AUTH=false` ve en az 32 rastgele baytlık `JWT_SECRET` ayarla. API'ye `Authorization: Bearer …` ile HS256, `iss=trsql`, `aud=trsql-api`, `sub` (UUID), `tenant_id=00000000-0000-0000-0000-000000000065`, `iat`, `exp` içeren harici imzalı token gönder. Tek demo şirketi ve analist rolü desteklenir. Arayüzde henüz JWT giriş ekranı yoktur.

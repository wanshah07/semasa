# Sandaran dan cara pulihkan

Semasa menyimpan datanya ke Google Drive sekali sehari pada 04:35 MYT (`backend/semasa/backup.py`, `.github/workflows/backup.yml`).

- **Di mana:** `Semasa/Sandaran/<tahun>/<bulan>/semasa-<tarikh>.zip`, dalam Google Drive yang sama dengan resit (`settings.receipts.drive_account`).
- **Apa isinya:** satu fail JSON bagi setiap jadual, dan `_about.json` (bila dibuat, berapa baris setiap jadual, jadual yang gagal dibaca).
- **Apa yang tiada:** kunci API, token dan log masuk; pautan kalendar telefon; tajuk berita, suapan regulatori, log dan penggunaan API (boleh dibaca semula atau tidak diperlukan); fail gambar dan video (kekal dalam storan Supabase).
- **Berapa lama:** 31 hari terakhir, dan fail pertama setiap bulan. Yang lama dipindah ke tong sampah Drive, bukan dipadam terus.
- **Semak:** baris terakhir halaman Perancang menunjukkan sandaran terakhir, atau sebab ia gagal.
- **Buat sekarang:** GitHub → Actions → Backup → Run workflow, tandakan `force`.

## Pulihkan

1. Muat turun zip dan buka. Setiap `<jadual>.json` ialah senarai baris, sama seperti dalam pangkalan data.
2. **Satu jadual atau beberapa baris:** dalam Supabase → SQL editor, tampal baris yang diperlukan:

   ```sql
   insert into public.semasa_plans
   select * from json_populate_recordset(null::public.semasa_plans, '[ …baris daripada fail… ]'::json)
   on conflict do nothing;
   ```

   `on conflict do nothing` tidak menyentuh baris yang masih ada. Untuk mengembalikan nilai lama, padam baris itu dahulu.
3. **Projek baharu:** jalankan semua fail `supabase/*.sql` mengikut nombor, kemudian isi jadual induk dahulu (`semasa_businesses`, `semasa_clients`, `semasa_projects`, `semasa_subscriptions`, `media_generations`), baru yang lain. Masukkan semula semua kunci dan log masuk dengan tangan.

Jangan sekali-kali letak fail sandaran dalam repo ini: repo ini awam.

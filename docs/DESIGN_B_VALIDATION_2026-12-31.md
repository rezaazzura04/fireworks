# Verifikasi Desain B — 31 Desember 2026

## Ruang lingkup dan keputusan

Pekerjaan mengikuti `fireworks_desain_B_spec_dan_rencana.md`, Task 1 sampai 5,
di atas baseline `c9bccdc` pada branch `desain-b`. Tidak ada commit atau perubahan
konfigurasi Git yang dilakukan. Tidak ada dependency, skema database, deduplikasi,
clustering, toleransi snap, atau GeoJSON yang ditambahkan atau diubah. Isi `.env`
tidak dibaca dan aplikasi tidak dijalankan terhadap `backend/data/fire.db`.

Filter API tetap mencakup semua area jika `scope` tidak dikirim. UI dimulai dengan
`scope=indonesia`, yang berarti `province IS NOT NULL`, bukan batas resmi Indonesia.
Semua endpoint data terfilter menggunakan `Filters.sql()`: summary, points,
observations, CSV, timeseries, breakdown, grid, dan ranking provinsi.

Query health, facets, dan batas provinsi tetap global dengan sengaja. Query snapshot
`MAX(id)` ekspor juga tetap global; pemilihan dan penghitungan baris ekspor tetap
menggunakan filter yang sama. Tidak ditemukan endpoint analitik terfilter yang
melewati `Filters.sql()`.

Probe ketersediaan menggunakan summary tanpa filter, dengan parameter `probe` sebagai
penanda refresh. API mengabaikan parameter ini. Hasil terakhir dipertahankan selama
refresh agar scope tidak berpindah sementara. Fallback juga memeriksa
`detections_in_indonesia === null`: atribusi historis dapat membuat
`provinces_attributed` tetap non-null walaupun file batas tidak tersedia.

Headline memakai query aktif untuk jumlah, serta query yang sama tanpa `scope`
untuk jumlah unmatched dan pending. Umur yang ditampilkan adalah umur observasi
satelit terbaru yang tersimpan, dari health, bukan waktu ingest atau awal kebakaran.
Peta mendahului tiga KPI. Ranking dibatasi lima provinsi. Status produk mendapat
lebar penuh dan sel yang membungkus teks.

## Hasil pengujian

### Lulus

- Backend `.venv`: 93 tes lulus dari `test_validation.py`, `test_config.py`,
  `test_status_and_scheduler.py::test_status_states`, dan
  `test_provinces_integration.py::test_scope_sql_preserves_default_and_combines_parameterized_filters`.
- Tiga tes lainnya dalam `test_frozen_p32a1_unchanged.py` lulus.
- Frontend `tsc --noEmit` lulus.
- Frontend Vitest: 141 tes lulus, 13 berkas, tanpa skip pada suite penuh terakhir.
- Vite production build lulus. Peringatan ukuran bundle di atas 500 kB tetap ada.
- `git diff --check` lulus; Git hanya memberikan pemberitahuan konversi LF/CRLF.
- Tes otomatis mencakup default scope, fallback batas, atribusi historis tanpa batas,
  headline dan umur, unmatched/pending, query ranking lima provinsi, urutan DOM,
  tooltip fokus/hover/Escape, garis titik terang, serta kontras token abu/hijau
  minimal 4,5:1 pada kedua latar di kedua tema.

### Gagal

`test_pinned_files_are_byte_identical_to_the_p32a1_baseline` gagal karena
`backend/app/filters.py` berubah. Tidak ada berkas pin yang hilang dan tidak ada
berkas frozen lain yang berubah menurut tes tersebut. Perubahan filter merupakan
Task 1 yang disetujui; pin dan standar tes tidak dilonggarkan atau diperbarui.
Akibatnya, backend belum dapat dinyatakan seluruhnya hijau.

### Belum diuji

- `test_indonesia_scope_reconciles_every_endpoint` macet di sandbox dan dihentikan.
  Full suite backend serta verifikasi HTTP 422 dan rekonsiliasi lintas endpoint
  belum memperoleh hasil baru. Hasil backend sebelumnya yang dilaporkan pemilik
  tidak dianggap sebagai hasil verifikasi perubahan ini.
- Keyboard dan screen reader di browser nyata, zoom 200%, WebGL, tampilan sempit,
  dan tabel status pada viewport 1366 px belum diuji secara visual. Tes jsdom
  tidak membuktikan layout browser.

Temp pytest ditempatkan di `D:\fireworks-ops-fixes\.tmp\design-b-*`, bukan
`D:\fw-pytest-tmp`, agar tetap dalam workspace yang dapat ditulis sandbox.

## Review

Reviewer terpisah memeriksa diff baca-saja. Dua temuan penting diperbaiki dengan
tes yang terlebih dahulu gagal, lalu lulus: fallback saat batas hilang tetapi
atribusi historis tersedia, serta Escape untuk tooltip dengan fokus tetap.
Urutan KPI juga diselaraskan menjadi Total FRP, High confidence, Provinces affected.

Temuan tersisa:

`backend/tests/pins/frozen_p32a1_files.txt:L8: Pin filters.py masih mengacu baseline sebelum scope. Pertahankan pin sampai kebijakan perubahan baseline disetujui; suite backend belum hijau.`

## Berkas yang berubah

- `backend/app/filters.py`
- `backend/tests/test_provinces_integration.py`
- `frontend/src/components/AppShell.tsx`
- `frontend/src/components/FilterBar.tsx`
- `frontend/src/components/FireMap.tsx`
- `frontend/src/components/Headline.tsx` (baru)
- `frontend/src/components/KpiCard.tsx`
- `frontend/src/components/KpiRow.tsx`
- `frontend/src/filters/FilterContext.tsx`
- `frontend/src/filters/query.ts`
- `frontend/src/styles/app.css`
- `frontend/src/styles/tokens.css`
- `frontend/src/test/design-b-accessibility.test.tsx` (baru)
- `frontend/src/test/map.test.tsx`
- `frontend/src/test/query.test.ts`
- `frontend/src/test/realtime.test.tsx`
- `frontend/src/test/shell.test.tsx`
- Dokumen verifikasi ini.

Build memperbarui `frontend/dist/`, yang diabaikan Git. Artefak sementara hasil
tes berada di `.tmp/` dan juga diabaikan Git.

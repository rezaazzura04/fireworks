# FireWorks: catatan operasional dan keputusan (2026-12-30)

Status: perbaikan di folder ini belum dipasang di C:\fw-run\FireWorks. Baseline P3.2a.4, database, dan GeoJSON tidak disentuh. Tidak ada rilis baru.

## Apa yang berubah

| Berkas | Perubahan | Alasan (bukti) |
|---|---|---|
| run_fireworks_ingest.ps1 | log dibuat sebelum cek python; kode keluar 97/98/99 terdefinisi; timeout wrapper; retensi log; label SKIPPED_BUSY | `exit 98` dulu tanpa jejak; gagal membuat folder log keluar kode 1 (sama dengan "ingest gagal"); `-Wait` tanpa batas; log menumpuk |
| frontend/package.json + package-lock.json | jsdom ^25.0.0 menjadi ^31.3.0 | npm audit 30 Des 2026: 4 advisory (ws, semver, parse5, jsdom), semuanya dev/test-only. Hasil: 0 vulnerabilities |
| frontend/src/test/maplibre-worker.test.ts | tes baru, 3 kasus | wiring worker MapLibre di main.tsx tidak punya tes |
| alt-lock-ws-semver-only/ | alternatif: package.json asli + lock yang hanya menaikkan ws dan semver | untuk mesin dengan Node di bawah batas jsdom 31 (sisa 2 advisory high pada parse5/jsdom, dev-only) |

## Kode keluar wrapper (nilai LastTaskResult)

0 ok. 1 ingest gagal atau parsial. 2 config error. 3 dilewati karena lock dipegang run lain, bukan kegagalan. 97 timeout wrapper, python dibunuh bersama proses anaknya. 98 python.exe tidak ditemukan. 99 error wrapper. Kode 0 sampai 3 berasal dari ingest_once.py; 97 sampai 99 milik wrapper.

## Timeout: dari mana angkanya

Default FirmsClient: timeout 30 detik per fase, 3 retry (backoff 1, 2, 4 detik), 3 sumber, Retry-After maksimal 120 detik. Run normal 2 sampai 4 detik (dari timestamp run di DB). Jalur terburuk yang masih bisa berhasil (semua percobaan timeout) = 3 x (4 x 30 + 7) = 381 detik, sekitar 6,4 menit; model ini cocok dengan simulasi skala kecil (45,4 detik pada timeout 2 detik). Respons yang menetes pelan tidak punya batas total sama sekali (terukur lebih dari 100 detik pada timeout 2 detik).

Jendela yang masuk akal: lebih dari 6,4 menit (supaya run yang akan berhasil di percobaan akhir tidak terbunuh), paling lama 15 menit (lebih dari itu `IgnoreNew` membuang satu siklus), dan di bawah TTL lock 30 menit. Wrapper memakai 600 detik. ExecutionTimeLimit task sebaiknya sedikit di atasnya, misalnya 12 menit, supaya timeout wrapper berjalan lebih dulu dan menulis log. Catatan ini menggantikan saran PT10M sebelumnya, yang akan berlomba dengan timeout wrapper.

TTL lock 30 menit tidak diubah. Setelah proses mati paksa, baris running menahan lock sampai TTL habis: run berikutnya keluar kode 3, lalu pulih sendiri (terukur pada simulasi dengan TTL 1 menit). Pada kadensi 15 menit artinya 30 sampai 45 menit tanpa ingest, dan data tertambal lewat DAY_RANGE.

## Yang sudah diuji, dan yang belum

Diuji langsung (sandbox Linux, PowerShell 7.7.1, stub pengganti python, bukan Windows PowerShell 5.1): kode 0, 1, 2, 3, 97, 98, 99; stdout dan stderr terpisah di log; berkas sementara terhapus; timeout membunuh proses dan cucunya (batas 5 detik, selesai 7 detik); retensi hanya menghapus ingest-*.log lebih tua dari batas dan stdout/stderr .tmp lebih tua dari 1 hari; default parameter sama dengan path lama. Frontend dari salinan bersih: npm ci, tsc bersih, 133 dari 133 tes lulus, build identik dengan dist sebelumnya, 0 vulnerabilities; tes baru gagal tepat pada empat mutasi yang disengaja.

Belum diuji di Windows PowerShell 5.1: `$proc.Handle` untuk menjaga ExitCode (ada guard: ExitCode kosong menjadi kode 99, tidak pernah `exit 0`; tidak bisa direproduksi di PS 7, jadi guard belum pernah teruji gagal), jalur `taskkill /T /F`, `Get-ChildItem -File`. Belum diuji: XML Task Scheduler (belum diterima), reboot, listrik putus, run dengan python asli lewat wrapper baru. Acceptance criteria reboot test tetap berlaku sebagai penentu.

## Dua syarat Node

jsdom 31 mensyaratkan Node ^22.22.2 atau ^24.15.0 atau >=26. Node 24.22.1 di mesin Windows memenuhi. README masih menulis "Node 18+", yang sudah tidak benar sejak Vitest 4 (butuh Node 20 ke atas). Jika suatu mesin memakai Node lebih rendah, pakai alt-lock-ws-semver-only.

## Belum diputuskan (sengaja tidak diubah)

1. GeoJSON aktif (SHA-256 diawali 1147408d, 15 geometri di-repair). Empat tes opt-in (backend/tests/test_boundaries.py baris 108 dan 118, test_boundaries_public.py baris 20, dan satu tes kualifikasi) masih menunjuk file lama (97f23f73, 2 repair, miss Ambon/Bengkulu/Jayapura). backend/data/boundaries/README.md baris 13 dan docs/GEOGRAPHIC_DATA_PROVENANCE.md baris 52 juga masih menyebut sumber lama. Mengubahnya sama dengan menerima dataset baru, sementara lisensi dan sumber belum terverifikasi. Itu keputusan pemilik proyek.
2. Snap 3 km: belum ada catatan keputusan di docs baseline (default strict 0). Dengan strict, validator gagal di Padang; dengan 3 km lulus 41 dari 41 titik kontrol buatan proyek.
3. Pengaturan Task Scheduler: menunggu hasil Export-ScheduledTask.

## Higiene arsip

backend/.env ikut terbungkus di FireWorks.zip. Pastikan key lama yang ada di dalamnya sudah dicabut di FIRMS, dan jangan memasukkan .env, fire.db, .venv, atau node_modules ke arsip yang dibagikan.

## Cara memasang (setelah backup berkas lama)

1. Simpan salinan run_fireworks_ingest.ps1 yang dipakai Task, lalu ganti isinya dengan versi di folder ini. Argumen Task tidak berubah.
2. Salin frontend/package.json, frontend/package-lock.json, dan frontend/src/test/maplibre-worker.test.ts ke C:\fw-run\FireWorks\frontend\. Jalankan `npm ci`, `npx tsc --noEmit`, `npx vitest run` (harus 133 lulus), `npm audit`.
3. Setel ExecutionTimeLimit task ke 12 menit setelah XML diperiksa.

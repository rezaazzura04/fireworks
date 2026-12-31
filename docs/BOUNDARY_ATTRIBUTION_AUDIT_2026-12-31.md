# Audit atribusi batas dan verifikasi poles UI — 31 Desember 2026

## Bukti sumber dan lisensi

**TERBUKTI dari berkas lokal:** file
`backend/data/boundaries/indonesia-38-provinces.geojson` memiliki SHA-256
`1147408da06361773983128b36e92bb2b942bf53f4fdc97731815f0378797828`.
Hash ini sama dengan `source-geojson-indonesia/SOURCE-METADATA.txt`, yang mencatat:

- Arsip sumber: `GeoJson-Indonesia-38-Provinsi-main.zip`.
- Jalur sumber: `Provinsi/38 Provinsi Indonesia - Provinsi.json`.
- README sumber menyebut SHP dari `geoservice.big.go.id`.
- LICENSE yang disimpan menyatakan MIT, Copyright 2024 Ardian Saputra Hasibuan.

Lisensi repository tidak dengan sendirinya membuktikan izin penggunaan atau
redistribusi geometri dasar BIG. Dokumen syarat sumber geometri tersebut belum
diverifikasi. Klaim sumber di README adalah klaim repository, bukan bukti bahwa
file ini merupakan batas resmi atau produk BIG yang tidak berubah.

**TERBUKTI dari kode dan dokumentasi:** `AboutPage.tsx` masih menyebut
“Indonesia GeoJSON & TopoJSON Maps (38 Provinces)”, CC BY 4.0. README batas
menghubungkan sumber tersebut ke repository
`denyherianto/indonesia-geojson-topojson-maps-with-38-provinces` dan hash
`97f23f738c7aa66836b971d76381c009a34c6aaefe9c982e85f060e678402027`.
Hash dan metadata itu berbeda dari berkas lokal sekarang. Karena itu atribusi UI
belum dapat dianggap cocok dengan dataset lokal `1147408d`.

**BELUM DIUJI untuk proses yang sedang berjalan:** akses baca-saja ke
`http://127.0.0.1:8000/api/health` diblokir sandbox dengan `WinError 10013`.
Pemeriksaan header `/api/boundaries/provinces` tidak dapat dilanjutkan.
Konfigurasi default kode menunjuk file lokal di atas, tetapi konfigurasi runtime
dapat menggantinya. Isi `.env` tidak dibaca. Audit ini tidak menyatakan bahwa file
lokal tersebut pasti merupakan file yang dimuat proses backend saat ini.

Untuk membuktikan kecocokan runtime, bukti yang diperlukan adalah `provinces.version`
dari health dan header `X-Boundary-Source-SHA256` dari endpoint batas. Metadata
yang disimpan di repository harus cocok dengan hash sumber itu. Bukti ini tidak
memerlukan isi secret atau perubahan database.

Teks atribusi UI, README sumber lama, GeoJSON, snap, dan file yang di-pin tidak
diubah. Perubahan teks atribusi menunggu keputusan pemilik proyek.

## Perubahan poles

- Dalam scope Indonesia, Regional dan Provinces affected melaporkan jumlah di luar
  poligon yang disembunyikan. Query pembanding mempertahankan waktu, satelit,
  confidence, dan provinsi; hanya `scope` yang dilepas. Pending dilaporkan terpisah.
  Jika hitungan tidak tersedia, UI tidak menggantinya dengan nol.
- All areas tetap menampilkan coverage dari seluruh baris yang sesuai filter.
- Peta memakai bounds Indonesia yang sama, padding awal/reset 48 px, dan tombol
  zoom di kanan atas agar tidak menutupi Aceh di kiri atas. Posisi kanan atas juga
  menghindari legenda di kiri bawah.
- Label Semua area diganti menjadi All areas. About mendapat penjelasan scope.
- Angka headline memakai ukuran responsif 32–48 px.
- Grup definisi status About memakai `Fragment` dengan key pada tingkat list.

## Pengujian

Tes baru dijalankan sebelum implementasi dan mencatat lima kegagalan yang sesuai:
penjelasan/key About, coverage KPI, coverage Regional, angka/label headline, serta
padding/kontrol peta. Setelah perubahan dan penyesuaian tes lama sesuai scope,
suite akhir menghasilkan:

- **LULUS:** 146 tes Vitest, 14 berkas, tanpa skip pada suite penuh.
- **LULUS:** `tsc --noEmit`.
- **LULUS:** `npm run build`. Peringatan bundle di atas 500 kB masih ada.
- **LULUS:** review baca-saja terpisah; tidak ditemukan bug baru pada diff poles.
- **LULUS:** pemeriksaan daftar perubahan tidak menemukan file yang di-pin,
  perubahan backend, atau perubahan manifest dependency.
- **BELUM DIUJI:** tampilan peta/WebGL di browser nyata, layout responsif/zoom 200%,
  dan sumber batas runtime. Uji MapLibre memakai mock; uji padding tidak membuktikan
  hasil visual pada semua ukuran layar.
- **TIDAK DIJALANKAN ULANG:** suite backend, karena putaran ini hanya mengubah UI.
  Kegagalan pin dari putaran Desain B sebelumnya tidak diubah dalam putaran ini.

Tes refresh tetap memverifikasi bahwa poll health yang tidak mengubah data tidak
memicu request data tambahan. Pengambilan coverage dilakukan di hook induk agar
loading kartu tidak membongkar dan memasang ulang request yang sama.

Tidak ada commit atau perubahan konfigurasi Git. Database, dependency, GeoJSON,
dan toleransi snap tetap utuh.

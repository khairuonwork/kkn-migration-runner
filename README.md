# KKN migration runner

Terminal UI untuk memindahkan PostgreSQL Supabase ke PostgreSQL lokal.

Runner mengambil **schema dan data langsung dari Supabase**. Karena itu ia tidak
membutuhkan path repository aplikasi atau `MIGRATION_COMMAND`.

## Konfigurasi

Salin `.env.example` menjadi `.env`. File itu hanya memiliki dua nilai:

```dotenv
SOURCE_DATABASE_URL=...
TARGET_DATABASE_URL=...
```

## Menjalankan

```bash
source .venv/bin/activate
kkn-migration
```

Menu yang tersedia:

1. **Ambil struktur Supabase**: membuat `artifacts/source-schema.sql` dan
   `artifacts/source-inventory.json`.
2. **Rehearsal migration**: mengambil full dump schema dan data dari schema
   yang dipilih, lalu restore ke target database kosong.
3. **Big-bang migration**: proses yang sama setelah semua write ke Supabase
   dibekukan.

Default schema adalah `public`. Schema internal Supabase seperti `auth` dan
`storage` tidak masuk kecuali dipilih secara sadar.

## Batas aman

- Target harus kosong. Runner tidak menghapus tabel, database, atau volume.
- Runner tidak mengganti `DATABASE_URL` aplikasi.
- Archive dan hasil struktur berada di `artifacts/` dan tidak masuk Git.
- Big-bang meminta operator mengetik `BIG-BANG` sebagai konfirmasi write
  Supabase sudah berhenti.
- Setelah hasil JSON memberi `ready_for_switch: true`, operator mengganti
  connection aplikasi dan menjalankan smoke test.


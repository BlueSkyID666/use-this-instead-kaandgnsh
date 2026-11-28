# Katkı rehberi

Liste tek bir kaynaktan üretilir: `data/software_alternatives.json`. README ve site (`docs/`) elle düzenlenmez.

## Girdi ekleme

İlgili kategorinin `items` dizisine ekle:

```json
{
  "for": "Ücretli yazılım adı, varsa ikincisi",
  "use": "Alternatifin adı",
  "repo": "sahip/repo",
  "desc": "Bir cümlelik Türkçe açıklama: ne işe yarar, neden iyi.",
  "tags": ["self-host", "web"]
}
```

- `repo`: GitHub `sahip/repo`. Proje GitHub'da değilse `repo` yerine `url` ver (GitLab, Codeberg, KDE Invent…).
- `tags`: `self-host`, `web`, `masaüstü`, `mobil`, `cli` değerlerinden uygun olanlar.
- Yıldız, lisans ve güncellik bilgisini yazma; betik GitHub API'den çeker.

## Kabul ölçütleri

- Açık kaynak ya da kaynağı açık ve ücretsiz kullanılabilir olmalı.
- Arşivlenmiş projeler eklenmez. 2 yıldır kod gelmeyen projeler listede "durgun" diye işaretlenir.
- Ücretli yazılımın kendi SDK'sı, CLI'si ya da istemci kütüphanesi alternatif sayılmaz.
- Aynı kategoride aynı proje iki kez yer almaz.

## Denetleme

```sh
python3 scripts/build.py --check                        # şema denetimi
GITHUB_TOKEN=$(gh auth token) python3 scripts/build.py --verify   # repo doğrulama + üretim
python3 -m http.server -d docs                          # siteyi yerelde aç
```

`--verify` bulunamayan repoları `BULUNAMADI`, taşınanları `TAŞINDI` diye yazar; taşınan adresler kaynağa kendiliğinden işlenir.

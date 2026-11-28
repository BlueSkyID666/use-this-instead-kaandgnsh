# Katkı rehberi

<p align="right"><a href="CONTRIBUTING.md">English</a> · <b>Türkçe</b></p>

Liste tek bir kaynaktan üretilir: `data/software_alternatives.json`. `README.md`, `README.tr.md` ve `docs/index.html` elle düzenlenmez.

## Girdi ekleme

İlgili kategorinin `items` dizisine ekle:

```json
{
  "for": "Paid product, optionally a second one",
  "use": "Alternatifin adı",
  "repo": "sahip/repo",
  "desc": "One English sentence: what it does and why it is good.",
  "desc_tr": "Bir cümlelik Türkçe açıklama.",
  "tags": ["self-host", "web"]
}
```

- `repo`: GitHub `sahip/repo`. Proje GitHub'da değilse `repo` yerine `url` ver (GitLab, Codeberg, KDE Invent…).
- `tags`: `self-host`, `web`, `desktop`, `mobile`, `cli` değerlerinden uygun olanlar.
- `re: true`: proje, ücretli bir ürünün protokolü, dosya biçimi, sürücüsü ya da motoru tersine mühendislikle çözülerek yazıldı.
- `for_tr` / `use_tr`: yalnız Türkçe metin İngilizceden farklıysa.
- Ana dil İngilizcedir: `desc` ve `for` İngilizce, Türkçesi `_tr` alanlarında.
- Yıldız, lisans ve güncellik bilgisini yazma; betik GitHub API'den çeker.

## Geniş katalog

`data/catalog.json`, `scripts/import_sources.py` tarafından awesome-selfhosted, Flathub, F-Droid ve Homebrew'den üretilir
([NOTICE.md](NOTICE.md)) ve haftalık tazelenir. Elle düzenlenmez: girdiyi kaynağında düzelt ya da uygun bir `for` eşleşmesiyle
elle seçilmiş listeye taşı. Arşivlenen ya da kaybolan repolar kendiliğinden çıkarılır.

## Kabul ölçütleri

- Açık kaynak ya da kaynağı açık ve ücretsiz kullanılabilir olmalı.
- Arşivlenmiş projeler eklenmez. 2 yıldır kod gelmeyen projeler "durgun" diye işaretlenir.
- Ücretli yazılımın kendi SDK'sı, CLI'si ya da istemci kütüphanesi alternatif sayılmaz.
- Tersine mühendislik projeleri birlikte çalışabilirlik ya da temiz oda çalışması olmalı. Crack, keygen, DRM kaldırma aracı eklenmez.
- Aynı kategoride aynı proje iki kez yer almaz.

## Denetleme

```sh
python3 scripts/build.py --check                                  # şema denetimi
GITHUB_TOKEN=$(gh auth token) python3 scripts/build.py --verify   # repo doğrulama + üretim
python3 -m http.server -d docs                                    # siteyi yerelde aç
```

`--verify` bulunamayanları `NOT FOUND`, taşınanları `MOVED`, arşivlenenleri `ARCHIVED` diye yazar; taşınan adresler kaynağa kendiliğinden işlenir.

# Buscador de Veículos - Android App

A native Android app for scraping vehicle offers from multiple Brazilian websites, built with Kotlin, Jetpack Compose, and modern Android architecture.

## Features

- **Single APK**: No external server dependencies
- **Multi-site scraping**: OLX, MercadoLivre, VIP Leilões, Superbid, Daniel Garcia Leilões
- **Parameter management**: Add, edit, and delete search parameters
- **Real-time results**: View scraped vehicle offers with filtering
- **Offline capable**: Results stored locally in Room database
- **Modern UI**: Built with Jetpack Compose and Material 3

## Architecture

- **Clean Architecture**: Data/Domain/Presentation layers
- **MVVM**: ViewModels with StateFlow for reactive UI
- **Dependency Injection**: Hilt for DI
- **Local Database**: Room for data persistence
- **Networking**: OkHttp for HTTP requests
- **HTML Parsing**: Jsoup for web scraping

## Tech Stack

- **Language**: Kotlin
- **UI**: Jetpack Compose + Material 3
- **Architecture**: MVVM + Clean Architecture
- **DI**: Hilt
- **Database**: Room
- **Networking**: OkHttp
- **Parsing**: Jsoup
- **Async**: Coroutines + Flow

## Project Structure

```
app/src/main/java/com/buscador/veiculos/
├── data/
│   ├── local/           # Room database and DAOs
│   ├── remote/          # Scraping services and network
│   └── repository/      # Repository implementations
├── domain/
│   ├── model/           # Data models
│   └── usecase/         # Business logic use cases
├── presentation/
│   ├── ui/              # Compose screens and ViewModels
│   └── MainActivity.kt  # Main activity
├── di/                  # Dependency injection modules
└── BuscadorApplication.kt
```

## Building the APK

1. **Open in Android Studio**:
   ```bash
   # Open the android-app directory in Android Studio
   ```

2. **Sync Project**: Let Android Studio sync Gradle files

3. **Build APK**:
   - Build > Build Bundle(s)/APK(s) > Build APK(s)
   - Or use: `./gradlew assembleDebug`

4. **Install on device**:
   - Enable Developer Options and USB Debugging
   - Connect device and run: `./gradlew installDebug`

## Usage

1. **Add Search Parameters**:
   - Tap "Adicionar Parâmetro" to add search criteria
   - Fill in brand, model, year range, price range, location
   - Tap "Salvar" to save parameters

2. **Search for Vehicles**:
   - Tap "Buscar Agora" in the top bar
   - Wait for scraping to complete (shows loading indicator)
   - View results in the list below

3. **View Results**:
   - Results show title, price, location, details
   - Each result shows the source website
   - Results are stored locally for offline viewing

## Configuration

The app uses `site_patterns.json` in assets to configure scraping patterns for each website. This file contains:
- Base URLs and search URL templates
- CSS selectors for extracting data
- Query parameter templates
- Detail field mappings

## Permissions

- `INTERNET`: Required for web scraping
- `ACCESS_NETWORK_STATE`: Check network connectivity

## Notes

- The app uses cleartext HTTP traffic (enabled in manifest) for scraping
- Scraping includes random delays to be respectful to websites
- Results are cached locally in Room database
- The app follows Android's modern architecture guidelines

## Troubleshooting

- **Build errors**: Ensure all dependencies are synced in Android Studio
- **Scraping fails**: Check internet connection and website availability
- **No results**: Verify search parameters are filled correctly
- **App crashes**: Check logcat for specific error messages



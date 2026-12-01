import 'package:flutter/widgets.dart';

class AppStrings {
  final Locale locale;
  const AppStrings(this.locale);

  bool get _isRu => locale.languageCode == 'ru';
  bool get _isKk => locale.languageCode == 'kk';

  String get settings => _isRu
      ? 'Настройки'
      : _isKk
          ? 'Баптаулар'
          : 'Settings';
  String get language => _isRu
      ? 'Язык'
      : _isKk
          ? 'Тіл'
          : 'Language';
  String get home => _isRu
      ? 'Главная'
      : _isKk
          ? 'Басты бет'
          : 'Home';
  String get search => _isRu
      ? 'Поиск'
      : _isKk
          ? 'Іздеу'
          : 'Search';
  String get library => _isRu
      ? 'Медиатека'
      : _isKk
          ? 'Кітапхана'
          : 'Library';
  String get profile => _isRu
      ? 'Профиль'
      : _isKk
          ? 'Профиль'
          : 'Profile';
  String get discoverMusic => _isRu
      ? 'Открой музыку'
      : _isKk
          ? 'Музыканы ашыңыз'
          : 'Discover Music';
  String get recognizeSong => _isRu
      ? 'Распознать песню'
      : _isKk
          ? 'Әнді тану'
          : 'Recognize Song';
  String get musicAssistant => _isRu
      ? 'Музыкальный помощник'
      : _isKk
          ? 'Музыкалық көмекші'
          : 'Music assistant';
  String get retry => _isRu
      ? 'Повторить'
      : _isKk
          ? 'Қайталау'
          : 'Retry';
  String get recommendedForYou => _isRu
      ? 'Рекомендовано для вас'
      : _isKk
          ? 'Сізге ұсынылады'
          : 'Recommended for You';
  String get myWave => _isRu
      ? 'Моя волна'
      : _isKk
          ? 'Менің толқыным'
          : 'My Wave';
  String get popularTracks => _isRu
      ? 'Популярные треки'
      : _isKk
          ? 'Танымал тректер'
          : 'Popular tracks';
  String get browseByMood => _isRu
      ? 'По настроению'
      : _isKk
          ? 'Көңіл-күй бойынша'
          : 'Browse by Mood';
  String get moodTracks => _isRu
      ? 'Треки по настроению'
      : _isKk
          ? 'Көңіл-күй тректері'
          : 'Mood Tracks';
  String get recentlyPlayed => _isRu
      ? 'Недавно слушали'
      : _isKk
          ? 'Жуырда тыңдалғандар'
          : 'Recently Played';
  String get moodHappy => _isRu
      ? 'Радостное'
      : _isKk
          ? 'Көңілді'
          : 'Happy';
  String get moodSad => _isRu
      ? 'Грустное'
      : _isKk
          ? 'Мұңды'
          : 'Sad';
  String get moodEnergetic => _isRu
      ? 'Энергичное'
      : _isKk
          ? 'Қуатты'
          : 'Energetic';
  String get moodChill => _isRu
      ? 'Спокойное'
      : _isKk
          ? 'Баяу'
          : 'Chill';
  String get moodRomantic => _isRu
      ? 'Романтика'
      : _isKk
          ? 'Романтикалық'
          : 'Romantic';
  String get moodDark => _isRu
      ? 'Тёмное'
      : _isKk
          ? 'Қараңғы'
          : 'Dark';
  String get yourLibrary => _isRu
      ? 'Ваша медиатека'
      : _isKk
          ? 'Сіздің кітапханаңыз'
          : 'Your Library';
  String get playlists => _isRu
      ? 'Плейлисты'
      : _isKk
          ? 'Плейлисттер'
          : 'Playlists';
  /// Подборки қазақ / орыс хитов на главном экране
  String get homeFeaturedHitsPlaylists => _isRu
      ? 'Қазақ және орыс хиттері'
      : _isKk
          ? 'Қазақ және орыс хиттері'
          : 'Kazakh & Russian hits';
  String get liked => _isRu
      ? 'Избранное'
      : _isKk
          ? 'Ұнағандар'
          : 'Liked';
  String get noPlaylistsYet => _isRu
      ? 'Плейлистов пока нет'
      : _isKk
          ? 'Әзірге плейлист жоқ'
          : 'No playlists yet';
  String get noLikedTracks => _isRu
      ? 'Нет понравившихся треков'
      : _isKk
          ? 'Ұнаған тректер жоқ'
          : 'No liked tracks';
  String get pinned => _isRu
      ? 'Закреплено'
      : _isKk
          ? 'Бекітілген'
          : 'Pinned';
  String get pinPlaylist => _isRu
      ? 'Закрепить плейлист'
      : _isKk
          ? 'Плейлистті бекіту'
          : 'Pin playlist';
  String get unpinPlaylist => _isRu
      ? 'Открепить плейлист'
      : _isKk
          ? 'Плейлистті босату'
          : 'Unpin playlist';
  String pinLimitReached(int max) => _isRu
      ? 'Можно закрепить только $max плейлиста'
      : _isKk
          ? 'Тек $max плейлистті бекітуге болады'
          : 'You can pin up to $max playlists';
  String get longPressToPin => _isRu
      ? 'Удерживайте карточку плейлиста для управления закрепом'
      : _isKk
          ? 'Бекітуді басқару үшін плейлист картасын ұстап тұрыңыз'
          : 'Long-press a playlist card to manage pinning';
  String trackCount(int count) => _isRu
      ? '$count треков'
      : _isKk
          ? '$count трек'
          : '$count tracks';
  String get newPlaylist => _isRu
      ? 'Новый плейлист'
      : _isKk
          ? 'Жаңа плейлист'
          : 'New Playlist';
  String get playlistName => _isRu
      ? 'Название плейлиста'
      : _isKk
          ? 'Плейлист атауы'
          : 'Playlist name';
  String get cancel => _isRu
      ? 'Отмена'
      : _isKk
          ? 'Бас тарту'
          : 'Cancel';
  String get create => _isRu
      ? 'Создать'
      : _isKk
          ? 'Құру'
          : 'Create';
  String get play => _isRu
      ? 'Играть'
      : _isKk
          ? 'Ойнату'
          : 'Play';
  String get shuffle => _isRu
      ? 'Перемешать'
      : _isKk
          ? 'Араластыру'
          : 'Shuffle';
  String get playAll => _isRu
      ? 'Играть всё'
      : _isKk
          ? 'Барлығын ойнату'
          : 'Play All';
  String get hide => _isRu
      ? 'Скрыть'
      : _isKk
          ? 'Жасыру'
          : 'Hide';
  String showAll(int count) => _isRu
      ? 'Показать все ($count)'
      : _isKk
          ? 'Барлығын көрсету ($count)'
          : 'Show all ($count)';
  String get albums => _isRu
      ? 'Альбомы'
      : _isKk
          ? 'Альбомдар'
          : 'Albums';
  String get artistNotFound => _isRu
      ? 'Артист не найден'
      : _isKk
          ? 'Әртіс табылмады'
          : 'Artist not found';
  String get albumNotFound => _isRu
      ? 'Альбом не найден'
      : _isKk
          ? 'Альбом табылмады'
          : 'Album not found';
  String get playlistNotFound => _isRu
      ? 'Плейлист не найден'
      : _isKk
          ? 'Плейлист табылмады'
          : 'Playlist not found';
  String get deletePlaylist => _isRu
      ? 'Удалить плейлист'
      : _isKk
          ? 'Плейлистті жою'
          : 'Delete Playlist';
  String get noTracksInPlaylist => _isRu
      ? 'В этом плейлисте нет треков'
      : _isKk
          ? 'Бұл плейлистте трек жоқ'
          : 'No tracks in this playlist';
  String get tapToRecognize => _isRu
      ? 'Нажмите для распознавания'
      : _isKk
          ? 'Тану үшін басыңыз'
          : 'Tap to Recognize';
  String get listening => _isRu
      ? 'Слушаем...'
      : _isKk
          ? 'Тыңдап тұр...'
          : 'Listening...';
  String get analyzing => _isRu
      ? 'Анализируем...'
      : _isKk
          ? 'Талданып жатыр...'
          : 'Analyzing...';
  String get songFound => _isRu
      ? 'Песня найдена!'
      : _isKk
          ? 'Ән табылды!'
          : 'Song Found!';
  String get notFound => _isRu
      ? 'Не найдено'
      : _isKk
          ? 'Табылмады'
          : 'Not Found';
  String get playNearDevice => _isRu
      ? 'Включите песню рядом с устройством'
      : _isKk
          ? 'Құрылғы жанында ән қосыңыз'
          : 'Play a song near your device';
  /// Shown while mic captures a short clip (duration set in [RecognitionScreen]).
  String get recordingSample => _isRu
      ? 'Запись фрагмента...'
      : _isKk
          ? 'Үзінді жазылуда...'
      : 'Recording a sample...';
  String get matchingFingerprint => _isRu
      ? 'Сопоставляем аудио-отпечаток...'
      : _isKk
          ? 'Аудио-таңбаны салыстыру...'
          : 'Matching audio fingerprint...';
  String get couldNotRecognize => _isRu
      ? 'Не удалось распознать песню. Попробуйте снова.'
      : _isKk
          ? 'Ән танылмады. Қайта көріңіз.'
          : 'Could not recognize the song. Try again.';
  String get details => _isRu
      ? 'Подробнее'
      : _isKk
          ? 'Толығырақ'
          : 'Details';
  String get startListening => _isRu
      ? 'Начать прослушивание'
      : _isKk
          ? 'Тыңдауды бастау'
          : 'Start Listening';
  String get tryAgain => _isRu
      ? 'Попробовать снова'
      : _isKk
          ? 'Қайта көру'
          : 'Try Again';
  String get searchHint => _isRu
      ? 'Поиск треков, артистов, альбомов...'
      : _isKk
          ? 'Трек, әртіс, альбом іздеу...'
          : 'Search tracks, artists, albums...';
  String get tabAll => _isRu
      ? 'Все'
      : _isKk
          ? 'Барлығы'
          : 'All';
  String get tabTracks => _isRu
      ? 'Треки'
      : _isKk
          ? 'Тректер'
          : 'Tracks';
  String get tabArtists => _isRu
      ? 'Артисты'
      : _isKk
          ? 'Әртістер'
          : 'Artists';
  String get tabAlbums => _isRu
      ? 'Альбомы'
      : _isKk
          ? 'Альбомдар'
          : 'Albums';
  String get tabLyrics => _isRu
      ? 'Тексты'
      : _isKk
          ? 'Мәтіндер'
          : 'Lyrics';
  String get aiSearch => _isRu
      ? 'ИИ-поиск'
      : _isKk
          ? 'AI іздеу'
          : 'AI Search';
  String get standardSearch => _isRu
      ? 'Обычный'
      : _isKk
          ? 'Қалыпты'
          : 'Standard';
  String get findMusic => _isRu
      ? 'Поиск музыки'
      : _isKk
          ? 'Музыка іздеу'
          : 'Find music';
  String get recentSearches => _isRu
      ? 'Недавние треки'
      : _isKk
          ? 'Соңғы тректер'
          : 'Recent tracks';
  String get browseGenres => _isRu
      ? 'Жанры'
      : _isKk
          ? 'Жанрлар'
          : 'Genres';
  String get tracksNotFound => _isRu
      ? 'Треки не найдены'
      : _isKk
          ? 'Тректер табылмады'
          : 'Tracks not found';
  String get artistsNotFound => _isRu
      ? 'Артисты не найдены'
      : _isKk
          ? 'Әртістер табылмады'
          : 'Artists not found';
  String get albumsNotFound => _isRu
      ? 'Альбомы не найдены'
      : _isKk
          ? 'Альбомдар табылмады'
          : 'Albums not found';
  String get lyricsNotFound => _isRu
      ? 'Тексты не найдены'
      : _isKk
          ? 'Мәтіндер табылмады'
          : 'Lyrics not found';
  String get nothingFound => _isRu
      ? 'Ничего не найдено'
      : _isKk
          ? 'Ештеңе табылмады'
          : 'Nothing found';
  String allCount(int count) => _isRu
      ? 'Все ($count)'
      : _isKk
          ? 'Барлығы ($count)'
          : 'All ($count)';
  String get unknown => _isRu
      ? 'Неизвестно'
      : _isKk
          ? 'Белгісіз'
          : 'Unknown';
  String get failedLoadProfile => _isRu
      ? 'Не удалось загрузить профиль'
      : _isKk
          ? 'Профильді жүктеу сәтсіз'
          : 'Failed to load profile';
  String get listeningHistory => _isRu
      ? 'История прослушиваний'
      : _isKk
          ? 'Тыңдау тарихы'
          : 'Listening History';
  String get likedSongs => _isRu
      ? 'Понравившиеся песни'
      : _isKk
          ? 'Ұнаған әндер'
          : 'Liked Songs';
  String get yourMusicStats => _isRu
      ? 'Ваша статистика'
      : _isKk
          ? 'Сіздің статистикаңыз'
          : 'Your Music Stats';
  String get statsLoadError => _isRu
      ? 'Не удалось загрузить статистику'
      : _isKk
          ? 'Статистиканы жүктеу сәтсіз'
          : 'Failed to load stats';
  String get historyLoadError => _isRu
      ? 'Не удалось загрузить историю'
      : _isKk
          ? 'Тарихты жүктеу сәтсіз'
          : 'Failed to load history';
  String get topGenres => _isRu
      ? 'Топ жанры'
      : _isKk
          ? 'Топ жанрлар'
          : 'Top genres';
  String get topArtists => _isRu
      ? 'Топ артисты'
      : _isKk
          ? 'Топ әртістер'
          : 'Top artists';
  String get activity30Days => _isRu
      ? 'Активность (30 дней)'
      : _isKk
          ? 'Белсенділік (30 күн)'
          : 'Activity (30 days)';
  String get statTime => _isRu
      ? 'Время'
      : _isKk
          ? 'Уақыт'
          : 'Time';
  String get statListens => _isRu
      ? 'Прослушиваний'
      : _isKk
          ? 'Тыңдаулар'
          : 'Listens';
  String get statUnique => _isRu
      ? 'Уникальных'
      : _isKk
          ? 'Бірегей'
          : 'Unique';
  String get statLikes => _isRu
      ? 'Лайков'
      : _isKk
          ? 'Лайктар'
          : 'Likes';
  String get historyEmpty => _isRu
      ? 'История пуста'
      : _isKk
          ? 'Тарих бос'
          : 'History is empty';
  String get logOut => _isRu
      ? 'Выйти'
      : _isKk
          ? 'Шығу'
          : 'Log Out';
  String get nowPlaying => _isRu
      ? 'СЕЙЧАС ИГРАЕТ'
      : _isKk
          ? 'ҚАЗІР ОЙНАП ТҰР'
          : 'NOW PLAYING';
  String get paused => _isRu
      ? 'ПАУЗА'
      : _isKk
          ? 'ПАУЗА'
          : 'PAUSED';
  String get next => _isRu
      ? 'Дальше'
      : _isKk
          ? 'Келесі'
          : 'Next';
  String get unknownArtist => _isRu
      ? 'Неизвестный артист'
      : _isKk
          ? 'Белгісіз әртіс'
          : 'Unknown Artist';
  String get loginSubtitle => _isRu
      ? 'Войдите, чтобы продолжить'
      : _isKk
          ? 'Жалғастыру үшін кіріңіз'
          : 'Sign in to continue';
  String get signInRequired => _isRu
      ? 'Войдите или зарегистрируйтесь, чтобы продолжить.'
      : _isKk
          ? 'Жалғастыру үшін кіріңіз немесе тіркеліңіз.'
          : 'Sign in or create an account to continue.';
  String get signInToOpenProfile => _isRu
      ? 'Чтобы открыть профиль, нужно войти в аккаунт.'
      : _isKk
          ? 'Профильді ашу үшін аккаунтқа кіру қажет.'
          : 'Sign in to open your profile.';
  String get signInToManagePlaylists => _isRu
      ? 'Добавлять треки в плейлисты можно только после входа.'
      : _isKk
          ? 'Тректерді плейлистке қосу үшін алдымен кіру керек.'
          : 'You need to sign in to add tracks to playlists.';
  String get signIn => _isRu
      ? 'Войти'
      : _isKk
          ? 'Кіру'
          : 'Sign In';
  String get signUp => _isRu
      ? 'Регистрация'
      : _isKk
          ? 'Тіркелу'
          : 'Sign Up';
  String get noAccount => _isRu
      ? 'Нет аккаунта?'
      : _isKk
          ? 'Аккаунт жоқ па?'
          : "Don't have an account?";
  String get hasAccount => _isRu
      ? 'Уже есть аккаунт?'
      : _isKk
          ? 'Аккаунтыңыз бар ма?'
          : 'Already have an account?';
  String get createAccount => _isRu
      ? 'Создать аккаунт'
      : _isKk
          ? 'Аккаунт құру'
          : 'Create Account';
  String get email => 'Email';
  String get username => _isRu
      ? 'Имя пользователя'
      : _isKk
          ? 'Пайдаланушы аты'
          : 'Username';
  String get password => _isRu
      ? 'Пароль'
      : _isKk
          ? 'Құпия сөз'
          : 'Password';
  String get enterEmail => _isRu
      ? 'Введите email'
      : _isKk
          ? 'Email енгізіңіз'
          : 'Enter email';
  String get invalidEmail => _isRu
      ? 'Некорректный email'
      : _isKk
          ? 'Email қате'
          : 'Invalid email';
  String get enterUsername => _isRu
      ? 'Введите имя пользователя'
      : _isKk
          ? 'Пайдаланушы атын енгізіңіз'
          : 'Enter username';
  String get min3Chars => _isRu
      ? 'Минимум 3 символа'
      : _isKk
          ? 'Кемі 3 таңба'
          : 'Min 3 characters';
  String get enterPassword => _isRu
      ? 'Введите пароль'
      : _isKk
          ? 'Құпия сөз енгізіңіз'
          : 'Enter password';
  String get min6Chars => _isRu
      ? 'Минимум 6 символов'
      : _isKk
          ? 'Кемі 6 таңба'
          : 'Min 6 characters';
  String get addedNext => _isRu
      ? 'Добавлено следующим'
      : _isKk
          ? 'Келесі болып қосылды'
          : 'Added next';
  String get addedToQueue => _isRu
      ? 'Добавлено в очередь'
      : _isKk
          ? 'Кезекке қосылды'
          : 'Added to queue';
  String get queueUpdated => _isRu
      ? 'Очередь обновлена'
      : _isKk
          ? 'Кезек жаңартылды'
          : 'Queue updated';
  String get queue => _isRu
      ? 'Очередь'
      : _isKk
          ? 'Кезек'
          : 'Queue';
  String get queueEmpty => _isRu
      ? 'Очередь пуста'
      : _isKk
          ? 'Кезек бос'
          : 'Queue is empty';
  String get waveRadio => _isRu
      ? 'Радио-поток для вас'
      : _isKk
          ? 'Сізге арналған радио ағыны'
          : 'Radio stream for you';
  String get tuneRecommendations => _isRu
      ? 'Настроить рекомендации'
      : _isKk
          ? 'Ұсыныстарды баптау'
          : 'Tune recommendations';
  String get configure => _isRu
      ? 'Настроить'
      : _isKk
          ? 'Баптау'
          : 'Configure';
  String get openQueue => _isRu
      ? 'Открыть очередь'
      : _isKk
          ? 'Кезекті ашу'
          : 'Open queue';
  String get coverUploadFailed => _isRu
      ? 'Не удалось загрузить обложку'
      : _isKk
          ? 'Мұқаба жүктелмеді'
          : 'Failed to upload cover';
  String get avatarUploadFailed => _isRu
      ? 'Не удалось загрузить аватар'
      : _isKk
          ? 'Аватар жүктелмеді'
          : 'Failed to upload avatar';
  String get addTracks => _isRu
      ? 'Добавить треки'
      : _isKk
          ? 'Трек қосу'
          : 'Add Tracks';
  String get addTrackToPlaylistFailed => _isRu
      ? 'Не удалось добавить трек'
      : _isKk
          ? 'Трек қосылмады'
          : 'Failed to add track';

  String get appName => _isRu
      ? 'Музыкальный сервис'
      : _isKk
          ? 'Музыка қызметі'
          : 'Music Service';
  String get addToPlaylist => _isRu
      ? 'В плейлист'
      : _isKk
          ? 'Плейлистке'
          : 'Add to Playlist';
  String get createNewPlaylist => _isRu
      ? 'Создать плейлист'
      : _isKk
          ? 'Плейлист құру'
          : 'Create New Playlist';
  String get createAndAdd => _isRu
      ? 'Создать и добавить'
      : _isKk
          ? 'Құру және қосу'
          : 'Create & Add';
  String addedToPlaylist(String name) => _isRu
      ? 'Добавлено в «$name»'
      : _isKk
          ? '«$name» плейлистіне қосылды'
          : 'Added to "$name"';
  String get alreadyInPlaylist => _isRu
      ? 'Уже в плейлисте'
      : _isKk
          ? 'Плейлистте бар'
          : 'Already in playlist';
  String get trackNotFound => _isRu
      ? 'Трек не найден'
      : _isKk
          ? 'Трек табылмады'
          : 'Track not found';
  String popularity(int value) => _isRu
      ? 'Популярность: $value'
      : _isKk
          ? 'Танымалдылық: $value'
          : 'Popularity: $value';
  String bpmValue(int b) => '$b BPM';
  String get noLyricsAvailable => _isRu
      ? 'Текст песни недоступен'
      : _isKk
          ? 'Ән мәтіні жоқ'
          : 'No lyrics available';
  String get lyricsSection => _isRu
      ? 'ТЕКСТ'
      : _isKk
          ? 'МӘТІН'
          : 'LYRICS';
  String get backToPlayer => _isRu
      ? 'К плееру'
      : _isKk
          ? 'Плеерге'
          : 'Back to player';
  String get karaoke => _isRu
      ? 'Караоке'
      : _isKk
          ? 'Караоке'
          : 'Karaoke';
  String get hoursShort => _isRu
      ? 'ч'
      : _isKk
          ? 'сағ'
          : 'h';
  String get minutesShort => _isRu
      ? 'мин'
      : _isKk
          ? 'мин'
          : 'min';
  String listensOnDate(int count) => _isRu
      ? '$count прослушиваний'
      : _isKk
          ? '$count тыңдау'
          : '$count listens';
}

extension AppStringsX on BuildContext {
  AppStrings get t => AppStrings(Localizations.localeOf(this));
}

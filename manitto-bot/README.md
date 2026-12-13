# 마니또 봇

1. Discord Developer Portal에서 Application과 Bot을 생성하고 토큰을 발급합니다. 토큰은 공개하지 마세요.
2. OAuth2 URL Generator에서 bot, applications.commands를 선택하고 View Channels, Send Messages, Embed Links, Read Message History 권한을 부여하여 서버에 초대합니다. 특권 인텐트는 필요하지 않습니다.
3. 이 폴더의 파일을 GitHub 저장소에 올리고 Railway에서 해당 저장소를 배포합니다.
4. Railway Variables에 DISCORD_TOKEN(봇 토큰), GUILD_ID(서버 ID, 선택), DB_PATH(/data/manitto.db)를 설정합니다. GUILD_ID를 지정하면 해당 서버에 명령어를 등록합니다.
5. Railway Volume을 /data에 마운트합니다. 볼륨 없이는 재배포 시 데이터가 사라질 수 있습니다. 복제본은 1개만 사용하세요.
6. /마니또모집으로 시작합니다. /마니또추첨은 최소 3명부터 가능하며 홀수도 지원합니다. /마니또확인으로 본인의 대상을 확인합니다. /마니또현황, /마니또결과, /마니또초기화는 관리자 전용입니다.

로컬 실행: pip install -r requirements.txt 후 환경변수 DISCORD_TOKEN을 설정하고 python bot.py 실행. 로컬에서는 DB_PATH를 생략하면 현재 폴더에 DB가 생성됩니다. .env.example은 설정 예시이며 자동 로드되지 않습니다.

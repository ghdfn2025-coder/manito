import os, sqlite3, random, asyncio
import discord
from discord import app_commands
from discord.ext import commands

path = os.getenv('DB_PATH', 'manitto.db')
os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
db = sqlite3.connect(path)
db.executescript('''CREATE TABLE IF NOT EXISTS events(guild INTEGER PRIMARY KEY, channel INTEGER, message INTEGER, closed INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS members(guild INTEGER, user INTEGER, target INTEGER, PRIMARY KEY(guild,user));''')
lock = asyncio.Lock()

def event(g):
    return db.execute('SELECT channel,message,closed FROM events WHERE guild=?',(g,)).fetchone()
def members(g):
    return db.execute('SELECT user,target FROM members WHERE guild=? ORDER BY user',(g,)).fetchall()
def embed(g, closed=False):
    e=discord.Embed(title='마니또 이벤트 참가 모집',description='참가하기 버튼을 눌러 주세요. 모집 마감 전까지 참가를 취소할 수 있습니다.' if not closed else '모집이 마감되었습니다. `/마니또확인`으로 배정 결과를 확인해 주세요.',color=0x8799bd)
    e.add_field(name='현재 참가 인원',value=f'{len(members(g))}명')
    return e

async def private(i, text):
    await i.response.send_message(text,ephemeral=True,allowed_mentions=discord.AllowedMentions.none())

class JoinView(discord.ui.View):
    def __init__(self, closed=False):
        super().__init__(timeout=None)
        for item in self.children: item.disabled=closed
    async def change(self,i,join):
        async with lock:
            g=i.guild_id; e=event(g)
            if not e or e[2] or e[1]!=i.message.id:
                return await private(i,'유효한 모집이 아니거나 이미 마감되었습니다.')
            exists=any(u==i.user.id for u,t in members(g))
            if exists==join: return await private(i,'이미 참가 중입니다.' if join else '참가 중이 아닙니다.')
            if join: db.execute('INSERT INTO members(guild,user) VALUES (?,?)',(g,i.user.id))
            else: db.execute('DELETE FROM members WHERE guild=? AND user=?',(g,i.user.id))
            db.commit()
            await private(i,'참가가 완료되었습니다.' if join else '참가가 취소되었습니다.')
            try: await i.message.edit(embed=embed(g),view=JoinView())
            except discord.HTTPException: pass
    @discord.ui.button(label='참가하기',style=discord.ButtonStyle.success,custom_id='manitto:join')
    async def join(self,i:discord.Interaction,b:discord.ui.Button): await self.change(i,True)
    @discord.ui.button(label='참가 취소',style=discord.ButtonStyle.secondary,custom_id='manitto:leave')
    async def leave(self,i:discord.Interaction,b:discord.ui.Button): await self.change(i,False)

class Bot(commands.Bot):
    async def setup_hook(self):
        self.add_view(JoinView())
        guild=os.getenv('GUILD_ID')
        if guild:
            obj=discord.Object(id=int(guild)); self.tree.copy_global_to(guild=obj); await self.tree.sync(guild=obj)
        else: await self.tree.sync()
bot=Bot(command_prefix='!',intents=discord.Intents.default())

@bot.tree.command(name='마니또모집',description='지정 채널에 참가 모집 버튼을 생성합니다.')
@app_commands.guild_only()
@app_commands.checks.has_permissions(administrator=True)
async def recruit(i:discord.Interaction, 채널:discord.TextChannel):
    async with lock:
        g=i.guild_id
        if event(g): return await private(i,'기존 이벤트가 있습니다. 초기화 후 다시 모집해 주세요.')
        await i.response.defer(ephemeral=True)
        try: msg=await 채널.send(embed=embed(g),view=JoinView())
        except discord.HTTPException: return await i.followup.send('채널에 메시지를 보낼 권한을 확인해 주세요.',ephemeral=True)
        db.execute('INSERT INTO events(guild,channel,message) VALUES (?,?,?)',(g,채널.id,msg.id)); db.commit()
        await i.followup.send(f'{채널.mention}에 모집 메시지를 생성했습니다.',ephemeral=True)

async def close_message(g,e):
    try:
        ch=bot.get_channel(e[0]) or await bot.fetch_channel(e[0]); msg=await ch.fetch_message(e[1]); await msg.edit(embed=embed(g,True),view=JoinView(True))
        return True
    except discord.HTTPException: return False

@bot.tree.command(name='마니또추첨',description='모집을 마감하고 마니또를 배정합니다.')
@app_commands.guild_only()
@app_commands.checks.has_permissions(administrator=True)
async def draw(i:discord.Interaction):
    async with lock:
        g=i.guild_id; e=event(g)
        if not e or e[2]: return await private(i,'진행 중인 모집이 없습니다.')
        ids=[u for u,t in members(g)]
        if len(ids)<3: return await private(i,'최소 3명이 필요합니다.')
        await i.response.defer(ephemeral=True)
        random.SystemRandom().shuffle(ids)
        with db:
            db.executemany('UPDATE members SET target=? WHERE guild=? AND user=?',[(ids[(n+1)%len(ids)],g,u) for n,u in enumerate(ids)])
            db.execute('UPDATE events SET closed=1 WHERE guild=?',(g,))
        ok=await close_message(g,e)
        await i.followup.send(f'{len(ids)}명 배정 완료. 참가자는 `/마니또확인`을 사용하면 됩니다.'+('' if ok else '\n모집 메시지 수정 실패: 기존 버튼은 작동하지 않습니다.'),ephemeral=True)

@bot.tree.command(name='마니또확인',description='자신의 미션 수행 대상을 확인합니다.')
@app_commands.guild_only()
async def check(i:discord.Interaction):
    e=event(i.guild_id)
    if not e or not e[2]: return await private(i,'아직 추첨이 완료되지 않았습니다.')
    r=db.execute('SELECT target FROM members WHERE guild=? AND user=?',(i.guild_id,i.user.id)).fetchone()
    if not r or not r[0]: return await private(i,'참가자가 아닙니다.')
    await i.response.defer(ephemeral=True)
    target_id = r[0]
    member = i.guild.get_member(target_id)
    if member is None:
        try:
            member = await i.guild.fetch_member(target_id)
        except discord.HTTPException:
            pass
    if member is None:
        try:
            member = await bot.fetch_user(target_id)
        except discord.HTTPException:
            pass
    name = discord.utils.escape_markdown(discord.utils.escape_mentions(member.display_name)) if member else f'이름 조회 실패 (ID: {target_id})'
    await i.followup.send(f'**마니또 배정 결과**\n당신의 미션 수행 대상은 <@{target_id}> 님입니다.\n**이름:** {name}\n정체가 드러나지 않도록 주의해 주세요.', ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

async def show(i,lines,title):
    await i.response.defer(ephemeral=True)
    chunk=title+'\n'
    for line in lines:
        if len(chunk)+len(line)>1800:
            await i.followup.send(chunk,ephemeral=True,allowed_mentions=discord.AllowedMentions.none()); chunk=''
        chunk+=line+'\n'
    if chunk: await i.followup.send(chunk,ephemeral=True,allowed_mentions=discord.AllowedMentions.none())

@bot.tree.command(name='마니또현황',description='참가자 명단을 확인합니다.')
@app_commands.guild_only()
@app_commands.checks.has_permissions(administrator=True)
async def status(i:discord.Interaction):
    rows=members(i.guild_id)
    await show(i,[f'<@{u}>' for u,t in rows],f'**참가자 {len(rows)}명**')

@bot.tree.command(name='마니또결과',description='전체 배정 관계를 비공개로 확인합니다.')
@app_commands.guild_only()
@app_commands.checks.has_permissions(administrator=True)
async def results(i:discord.Interaction):
    e=event(i.guild_id)
    if not e or not e[2]: return await private(i,'추첨이 완료되지 않았습니다.')
    await show(i,[f'<@{u}> → <@{t}>' for u,t in members(i.guild_id)],'**전체 배정 결과 (수행자 → 대상)**')

class ResetView(discord.ui.View):
    def __init__(self,user,g,e): super().__init__(timeout=60); self.user=user; self.g=g; self.e=e
    @discord.ui.button(label='초기화 확정',style=discord.ButtonStyle.danger)
    async def confirm(self,i:discord.Interaction,b:discord.ui.Button):
        if i.user.id!=self.user or not i.permissions.administrator: return await private(i,'권한이 없습니다.')
        async with lock:
            if event(self.g)!=self.e: return await private(i,'이벤트 상태가 변경되었습니다. 다시 실행해 주세요.')
            await i.response.edit_message(content='이벤트를 초기화했습니다.',view=None)
            with db:
                db.execute('DELETE FROM members WHERE guild=?',(self.g,)); db.execute('DELETE FROM events WHERE guild=?',(self.g,))
            try:
                ch=bot.get_channel(self.e[0]) or await bot.fetch_channel(self.e[0]); msg=await ch.fetch_message(self.e[1]); await msg.edit(embed=discord.Embed(title='마니또 이벤트 종료'),view=None)
            except discord.HTTPException: pass
        self.stop()
    @discord.ui.button(label='취소',style=discord.ButtonStyle.secondary)
    async def cancel(self,i:discord.Interaction,b:discord.ui.Button):
        if i.user.id!=self.user: return await private(i,'권한이 없습니다.')
        await i.response.edit_message(content='초기화를 취소했습니다.',view=None); self.stop()

@bot.tree.command(name='마니또초기화',description='참가자와 배정 결과를 삭제합니다.')
@app_commands.guild_only()
@app_commands.checks.has_permissions(administrator=True)
async def reset(i:discord.Interaction):
    e=event(i.guild_id)
    if not e: return await private(i,'초기화할 이벤트가 없습니다.')
    await i.response.send_message('모든 참가자 및 배정 결과를 삭제하시겠습니까?',view=ResetView(i.user.id,i.guild_id,e),ephemeral=True)

@bot.tree.error
async def error(i:discord.Interaction,e:app_commands.AppCommandError):
    msg='관리자만 사용할 수 있는 명령어입니다.' if isinstance(e,app_commands.MissingPermissions) else '명령어 처리 중 오류가 발생했습니다.'
    if i.response.is_done(): await i.followup.send(msg,ephemeral=True)
    else: await private(i,msg)
    if not isinstance(e,app_commands.MissingPermissions): print(repr(e),flush=True)

if __name__=='__main__': bot.run(os.environ['DISCORD_TOKEN'])

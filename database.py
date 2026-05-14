from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy import select, func, and_
import time
from datetime import datetime, date
from typing import List, Dict, Optional
from models import Base, User, Challenge, UserChallenge, Checkin
from config import DB_PATH


class Database:
    def __init__(self):
        self.engine = create_async_engine(
            f'sqlite+aiosqlite:///{DB_PATH}',
            echo=False
        )
        self.async_session = async_sessionmaker(
            self.engine,
            class_=AsyncSession,
            expire_on_commit=False
        )


    @staticmethod
    def get_current_timestamp() -> int:
        return int(time.time())

    @staticmethod
    def get_today_timestamp() -> int:
        today = date.today()
        return int(time.mktime(today.timetuple()))

    @staticmethod
    def format_timestamp(timestamp: int, format_str: str = "%Y-%m-%d %H:%M:%S") -> str:
        if isinstance(timestamp, str):
            try:
                timestamp = int(timestamp)
            except:
                return timestamp
        return datetime.fromtimestamp(timestamp).strftime(format_str)

    async def create_tables(self):
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)


    async def register_user(self, user_id: int, first_name: str, last_name: str = None) -> bool:
        async with self.async_session() as session:
            try:
                result = await session.execute(
                    select(User).where(User.user_id == user_id)
                )
                user = result.scalar_one_or_none()

                if not user:
                    user = User(
                        user_id=user_id,
                        first_name=first_name,
                        last_name=last_name,
                        registered_date=self.get_current_timestamp()
                    )
                    session.add(user)
                    await session.commit()
                    return True
                return False
            except Exception as e:
                await session.rollback()
                print(f"Ошибка регистрации: {e}")
                return False

    async def get_user(self, user_id: int) -> Optional[Dict]:
        async with self.async_session() as session:
            result = await session.execute(
                select(User).where(User.user_id == user_id)
            )
            user = result.scalar_one_or_none()

            if user:
                return {
                    'user_id': user.user_id,
                    'first_name': user.first_name,
                    'last_name': user.last_name,
                    'total_exp': user.total_exp,
                    'registered_date': user.registered_date,
                    'registered_date_str': self.format_timestamp(user.registered_date)
                }
            return None

    async def add_exp(self, user_id: int, exp: int) -> bool:
        async with self.async_session() as session:
            try:
                result = await session.execute(
                    select(User).where(User.user_id == user_id)
                )
                user = result.scalar_one_or_none()
                if user:
                    user.total_exp += exp
                    await session.commit()
                    return True
                return False
            except Exception as e:
                await session.rollback()
                return False


    async def get_all_challenges(self) -> List[Dict]:
        async with self.async_session() as session:
            result = await session.execute(
                select(Challenge).where(Challenge.is_active == True).order_by(Challenge.id)
            )
            challenges = result.scalars().all()
            return [
                {
                    'id': c.id,
                    'name': c.name,
                    'description': c.description,
                    'emoji': c.emoji,
                    'daily_goal': c.daily_goal,
                    'exp_reward': c.exp_reward,
                    'exp_penalty': c.exp_penalty,
                    'duration_days': c.duration_days
                }
                for c in challenges
            ]

    async def get_challenge(self, challenge_id: int) -> Optional[Dict]:
        async with self.async_session() as session:
            result = await session.execute(
                select(Challenge).where(Challenge.id == challenge_id)
            )
            challenge = result.scalar_one_or_none()
            if challenge:
                return {
                    'id': challenge.id,
                    'name': challenge.name,
                    'description': challenge.description,
                    'emoji': challenge.emoji,
                    'daily_goal': challenge.daily_goal,
                    'exp_reward': challenge.exp_reward,
                    'exp_penalty': challenge.exp_penalty,
                    'duration_days': challenge.duration_days
                }
            return None


    async def join_challenge(self, user_id: int, challenge_id: int) -> bool:
        async with self.async_session() as session:
            try:
                result = await session.execute(
                    select(UserChallenge).where(
                        and_(
                            UserChallenge.user_id == user_id,
                            UserChallenge.challenge_id == challenge_id,
                            UserChallenge.is_completed == False
                        )
                    )
                )
                if result.scalar_one_or_none():
                    return False

                challenge = await self.get_challenge(challenge_id)
                if not challenge:
                    return False

                start_date = self.get_current_timestamp()
                end_date = start_date + (challenge['duration_days'] * 24 * 60 * 60)

                user_challenge = UserChallenge(
                    user_id=user_id,
                    challenge_id=challenge_id,
                    start_date=start_date,
                    end_date=end_date,
                    is_completed=False,
                    total_checkins=0,
                    missed_days=0,
                    penalty_exp=0
                )
                session.add(user_challenge)
                await session.commit()
                return True
            except Exception as e:
                await session.rollback()
                print(f"Ошибка присоединения: {e}")
                return False

    async def get_user_challenges(self, user_id: int) -> List[Dict]:
        async with self.async_session() as session:
            result = await session.execute(
                select(UserChallenge, Challenge)
                .join(Challenge, UserChallenge.challenge_id == Challenge.id)
                .where(UserChallenge.user_id == user_id)
                .order_by(UserChallenge.start_date.desc())
            )
            rows = result.all()
            return [
                {
                    'id': uc.UserChallenge.id,
                    'challenge_id': uc.UserChallenge.challenge_id,
                    'start_date': uc.UserChallenge.start_date,
                    'start_date_str': self.format_timestamp(uc.UserChallenge.start_date, "%Y-%m-%d"),
                    'end_date': uc.UserChallenge.end_date,
                    'is_completed': uc.UserChallenge.is_completed,
                    'total_checkins': uc.UserChallenge.total_checkins,
                    'missed_days': uc.UserChallenge.missed_days,
                    'penalty_exp': uc.UserChallenge.penalty_exp,
                    'name': uc.Challenge.name,
                    'description': uc.Challenge.description,
                    'emoji': uc.Challenge.emoji,
                    'daily_goal': uc.Challenge.daily_goal,
                    'exp_reward': uc.Challenge.exp_reward,
                    'exp_penalty': uc.Challenge.exp_penalty,
                    'duration_days': uc.Challenge.duration_days
                }
                for uc in rows
            ]

    async def is_participating(self, user_id: int, challenge_id: int) -> bool:
        async with self.async_session() as session:
            result = await session.execute(
                select(UserChallenge).where(
                    and_(
                        UserChallenge.user_id == user_id,
                        UserChallenge.challenge_id == challenge_id,
                        UserChallenge.is_completed == False
                    )
                )
            )
            return result.scalar_one_or_none() is not None


    async def checkin(self, user_id: int, challenge_id: int) -> Dict:
        today_timestamp = self.get_today_timestamp()

        async with self.async_session() as session:
            try:
                if not await self.is_participating(user_id, challenge_id):
                    return {"success": False, "message": "❌ Вы не участвуете в этом челлендже"}

                result = await session.execute(
                    select(Checkin).where(
                        and_(
                            Checkin.user_id == user_id,
                            Checkin.challenge_id == challenge_id,
                            Checkin.checkin_date == today_timestamp
                        )
                    )
                )
                if result.scalar_one_or_none():
                    return {"success": False, "message": "❌ Вы уже отмечались сегодня"}

                challenge = await self.get_challenge(challenge_id)
                if not challenge:
                    return {"success": False, "message": "❌ Челлендж не найден"}

                checkin = Checkin(
                    user_id=user_id,
                    challenge_id=challenge_id,
                    checkin_date=today_timestamp,
                    exp_earned=challenge['exp_reward'],
                    created_at=self.get_current_timestamp()
                )
                session.add(checkin)

                result = await session.execute(
                    select(UserChallenge).where(
                        and_(
                            UserChallenge.user_id == user_id,
                            UserChallenge.challenge_id == challenge_id,
                            UserChallenge.is_completed == False
                        )
                    )
                )
                user_challenge = result.scalar_one_or_none()
                if user_challenge:
                    user_challenge.total_checkins += 1

                await self.add_exp(user_id, challenge['exp_reward'])

                await session.commit()

                return {
                    "success": True,
                    "message": f"✅ Отметка принята! +{challenge['exp_reward']} опыта",
                    "exp_earned": challenge['exp_reward']
                }
            except Exception as e:
                await session.rollback()
                print(f"Ошибка отметки: {e}")
                return {"success": False, "message": "❌ Произошла ошибка"}

    async def get_checkins_count(self, user_id: int, challenge_id: int) -> int:
        async with self.async_session() as session:
            result = await session.execute(
                select(func.count()).select_from(Checkin).where(
                    and_(
                        Checkin.user_id == user_id,
                        Checkin.challenge_id == challenge_id
                    )
                )
            )
            return result.scalar_one() or 0

    async def get_today_checkins(self, user_id: int) -> List[Dict]:
        today_timestamp = self.get_today_timestamp()
        async with self.async_session() as session:
            result = await session.execute(
                select(Checkin, Challenge)
                .join(Challenge, Checkin.challenge_id == Challenge.id)
                .where(
                    and_(
                        Checkin.user_id == user_id,
                        Checkin.checkin_date == today_timestamp
                    )
                )
            )
            rows = result.all()
            return [
                {
                    'challenge_id': c.Checkin.challenge_id,
                    'challenge_name': c.Challenge.name,
                    'emoji': c.Challenge.emoji,
                    'exp_earned': c.Checkin.exp_earned
                }
                for c in rows
            ]


    async def check_and_update_challenges(self):
        current_time = self.get_current_timestamp()

        async with self.async_session() as session:
            result = await session.execute(
                select(UserChallenge, Challenge)
                .join(Challenge, UserChallenge.challenge_id == Challenge.id)
                .where(
                    and_(
                        UserChallenge.is_completed == False,
                        UserChallenge.end_date != None,
                        UserChallenge.end_date <= current_time
                    )
                )
            )
            expired = result.all()

            for uc, challenge in expired:
                uc.is_completed = True

                total_possible_days = challenge.duration_days
                missed = total_possible_days - uc.total_checkins

                if missed > 0:
                    penalty = missed * challenge.exp_penalty
                    uc.missed_days = missed
                    uc.penalty_exp = penalty

                    await self.add_exp(uc.user_id, -penalty)
                    print(
                        f"⚠️ Пользователь {uc.user_id} пропустил {missed} дней в челлендже {challenge.name}, штраф: -{penalty} опыта")

            await session.commit()

    async def process_daily_check(self, user_id: int) -> List[Dict]:
        current_time = self.get_current_timestamp()
        today_timestamp = self.get_today_timestamp()

        async with self.async_session() as session:
            result = await session.execute(
                select(UserChallenge, Challenge)
                .join(Challenge, UserChallenge.challenge_id == Challenge.id)
                .where(
                    and_(
                        UserChallenge.user_id == user_id,
                        UserChallenge.is_completed == False
                    )
                )
            )
            user_challenges = result.all()

            penalties = []
            for uc, challenge in user_challenges:
                checkin_result = await session.execute(
                    select(Checkin).where(
                        and_(
                            Checkin.user_id == user_id,
                            Checkin.challenge_id == uc.challenge_id,
                            Checkin.checkin_date == today_timestamp
                        )
                    )
                )
                checkin = checkin_result.scalar_one_or_none()

                if not checkin and uc.end_date > current_time:
                    penalty = challenge.exp_penalty
                    uc.missed_days += 1
                    uc.penalty_exp += penalty

                    await self.add_exp(user_id, -penalty)

                    penalties.append({
                        'name': challenge.name,
                        'emoji': challenge.emoji,
                        'penalty': penalty
                    })

            await session.commit()
            return penalties

    async def get_challenge_progress(self, user_id: int, challenge_id: int) -> Dict:
        async with self.async_session() as session:
            result = await session.execute(
                select(UserChallenge, Challenge)
                .join(Challenge, UserChallenge.challenge_id == Challenge.id)
                .where(
                    and_(
                        UserChallenge.user_id == user_id,
                        UserChallenge.challenge_id == challenge_id
                    )
                )
            )
            row = result.first()

            if not row:
                return {}

            uc, challenge = row

            current_time = self.get_current_timestamp()
            days_passed = max(0, (current_time - uc.start_date) // (24 * 60 * 60))
            days_left = max(0, challenge.duration_days - days_passed)

            return {
                'name': challenge.name,
                'emoji': challenge.emoji,
                'duration_days': challenge.duration_days,
                'start_date': uc.start_date,
                'start_date_str': self.format_timestamp(uc.start_date, "%Y-%m-%d"),
                'days_passed': days_passed,
                'days_left': days_left,
                'checkins': uc.total_checkins,
                'missed_days': uc.missed_days,
                'penalty_exp': uc.penalty_exp,
                'total_possible_reward': uc.total_checkins * challenge.exp_reward,
                'is_completed': uc.is_completed,
                'exp_reward': challenge.exp_reward,
                'exp_penalty': challenge.exp_penalty
            }


    async def get_user_stats(self, user_id: int) -> Dict:
        user = await self.get_user(user_id)
        if not user:
            return {}

        async with self.async_session() as session:
            # Активные челленджи
            result = await session.execute(
                select(func.count()).select_from(UserChallenge).where(
                    and_(
                        UserChallenge.user_id == user_id,
                        UserChallenge.is_completed == False
                    )
                )
            )
            active_challenges = result.scalar_one() or 0

            # Завершенные челленджи
            result = await session.execute(
                select(func.count()).select_from(UserChallenge).where(
                    and_(
                        UserChallenge.user_id == user_id,
                        UserChallenge.is_completed == True
                    )
                )
            )
            completed_challenges = result.scalar_one() or 0

            # Общее количество отметок
            result = await session.execute(
                select(func.count()).select_from(Checkin).where(
                    Checkin.user_id == user_id
                )
            )
            total_checkins = result.scalar_one() or 0

            # Общий штраф
            result = await session.execute(
                select(func.sum(UserChallenge.penalty_exp)).where(
                    UserChallenge.user_id == user_id
                )
            )
            total_penalty = result.scalar_one() or 0

            # Серия за последние 30 дней
            month_ago = self.get_current_timestamp() - (30 * 24 * 60 * 60)
            result = await session.execute(
                select(func.count(func.distinct(Checkin.checkin_date)))
                .select_from(Checkin)
                .where(
                    and_(
                        Checkin.user_id == user_id,
                        Checkin.checkin_date >= month_ago
                    )
                )
            )
            streak = result.scalar_one() or 0

            # Прогресс по каждому активному челленджу
            user_challenges = await self.get_user_challenges(user_id)
            challenges_progress = []

            for uc in user_challenges:
                if not uc['is_completed']:
                    progress = await self.get_challenge_progress(user_id, uc['challenge_id'])
                    challenges_progress.append(progress)

            return {
                'first_name': user['first_name'],
                'total_exp': user['total_exp'],
                'active_challenges': active_challenges,
                'completed_challenges': completed_challenges,
                'total_checkins': total_checkins,
                'total_penalty': total_penalty,
                'streak': streak,
                'challenges_progress': challenges_progress
            }

    async def get_top_users(self, limit: int = 10) -> List[Dict]:
        async with self.async_session() as session:
            from sqlalchemy.orm import selectinload

            result = await session.execute(
                select(User)
                .options(selectinload(User.challenges))
                .order_by(User.total_exp.desc())
                .limit(limit)
            )
            users = result.scalars().all()

            top_users = []
            for u in users:
                active = sum(1 for uc in u.challenges if not uc.is_completed)
                top_users.append({
                    'user_id': u.user_id,
                    'first_name': u.first_name,
                    'last_name': u.last_name,
                    'total_exp': u.total_exp,
                    'active_challenges': active
                })

            return top_users

    async def get_user_rank(self, user_id: int) -> int:
        async with self.async_session() as session:
            user = await self.get_user(user_id)
            if not user:
                return 0

            result = await session.execute(
                select(func.count()).select_from(User).where(
                    User.total_exp > user['total_exp']
                )
            )
            rank = result.scalar_one() + 1
            return rank


    async def get_users_for_notify(self) -> List[Dict]:
        current_time = self.get_current_timestamp()
        today_timestamp = self.get_today_timestamp()

        async with self.async_session() as session:
            result = await session.execute(
                select(User).where(
                    and_(
                        User.notify_enabled == True,
                        User.last_notify_date < today_timestamp
                    )
                )
            )
            users = result.scalars().all()

            notify_users = []
            for user in users:
                today_checkins = await self.get_today_checkins(user.user_id)

                result = await session.execute(
                    select(UserChallenge).where(
                        and_(
                            UserChallenge.user_id == user.user_id,
                            UserChallenge.is_completed == False,
                            UserChallenge.end_date > current_time
                        )
                    )
                )
                active_challenges = result.scalars().all()

                if active_challenges and len(today_checkins) < len(active_challenges):
                    checked_ids = {c['challenge_id'] for c in today_checkins}
                    missed_challenges = [uc for uc in active_challenges if uc.challenge_id not in checked_ids]

                    if missed_challenges:
                        notify_users.append({
                            'user_id': user.user_id,
                            'first_name': user.first_name,
                            'missed_challenges': missed_challenges
                        })

            return notify_users

    async def update_last_notify(self, user_id: int):
        async with self.async_session() as session:
            result = await session.execute(
                select(User).where(User.user_id == user_id)
            )
            user = result.scalar_one_or_none()
            if user:
                user.last_notify_date = self.get_today_timestamp()
                await session.commit()

    async def process_midnight_penalties(self) -> List[Dict]:
        current_time = self.get_current_timestamp()
        today_timestamp = self.get_today_timestamp()

        async with self.async_session() as session:
            result = await session.execute(
                select(UserChallenge, Challenge)
                .join(Challenge, UserChallenge.challenge_id == Challenge.id)
                .where(
                    and_(
                        UserChallenge.is_completed == False,
                        UserChallenge.end_date > current_time
                    )
                )
            )
            user_challenges = result.all()

            penalties = []
            for uc, challenge in user_challenges:
                checkin_result = await session.execute(
                    select(Checkin).where(
                        and_(
                            Checkin.user_id == uc.user_id,
                            Checkin.challenge_id == uc.challenge_id,
                            Checkin.checkin_date == today_timestamp
                        )
                    )
                )
                checkin = checkin_result.scalar_one_or_none()

                if not checkin:
                    penalty = challenge.exp_penalty
                    uc.missed_days += 1
                    uc.penalty_exp += penalty
                    await self.add_exp(uc.user_id, -penalty)

                    penalties.append({
                        'user_id': uc.user_id,
                        'challenge_name': challenge.name,
                        'emoji': challenge.emoji,
                        'penalty': penalty
                    })

            await session.commit()
            return penalties


    async def init_default_challenges(self):
        async with self.async_session() as session:
            result = await session.execute(select(func.count()).select_from(Challenge))
            if result.scalar_one() == 0:
                default_challenges = [
                    ("Водный баланс", "Пейте 2 литра воды каждый день", "💧", "Выпить 2 литра воды", 10, 5, 30),
                    ("Утренняя зарядка", "Делайте зарядку каждое утро", "🏋️", "10 минут зарядки", 15, 8, 30),
                    ("Чтение книг", "Читайте 30 минут в день", "📚", "30 минут чтения", 20, 10, 21),
                    ("Английский язык", "Учите 10 новых слов", "🇬🇧", "10 слов английского", 12, 6, 30),
                    ("Медитация", "Медитируйте 10 минут", "🧘", "10 минут медитации", 15, 8, 14),
                    ("Здоровый сон", "Ложитесь спать до 23:00", "😴", "Лечь спать до 23:00", 10, 5, 30),
                    ("Прогулка", "Проходите 5000 шагов", "🚶", "5000 шагов", 12, 6, 30)
                ]
                for name, desc, emoji, goal, reward, penalty, duration in default_challenges:
                    session.add(Challenge(
                        name=name, description=desc, emoji=emoji,
                        daily_goal=goal, exp_reward=reward,
                        exp_penalty=penalty, duration_days=duration
                    ))
                await session.commit()
                print("✅ Добавлены стандартные челленджи с системой штрафов")
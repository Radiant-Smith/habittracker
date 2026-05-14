from sqlalchemy import Column, Integer, String, ForeignKey, UniqueConstraint, Boolean
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
import time

Base = declarative_base()


class User(Base):
    __tablename__ = 'users'

    user_id = Column(Integer, primary_key=True, autoincrement=False)
    first_name = Column(String, nullable=False)
    last_name = Column(String, nullable=True)
    total_exp = Column(Integer, default=0)
    registered_date = Column(Integer, default=int(time.time()))
    notify_enabled = Column(Boolean, default=True)
    last_notify_date = Column(Integer, default=0)

    challenges = relationship("UserChallenge", back_populates="user", cascade="all, delete-orphan")
    checkins = relationship("Checkin", back_populates="user", cascade="all, delete-orphan")


class Challenge(Base):
    __tablename__ = 'challenges'

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, nullable=False)
    description = Column(String, nullable=True)
    emoji = Column(String, nullable=True)
    daily_goal = Column(String, nullable=True)
    exp_reward = Column(Integer, default=10)
    exp_penalty = Column(Integer, default=5)
    duration_days = Column(Integer, default=30)
    is_active = Column(Boolean, default=True)

    users = relationship("UserChallenge", back_populates="challenge", cascade="all, delete-orphan")
    checkins = relationship("Checkin", back_populates="challenge", cascade="all, delete-orphan")


class UserChallenge(Base):
    __tablename__ = 'user_challenges'
    __table_args__ = (
        UniqueConstraint('user_id', 'challenge_id', name='unique_user_challenge'),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.user_id', ondelete='CASCADE'), nullable=False)
    challenge_id = Column(Integer, ForeignKey('challenges.id', ondelete='CASCADE'), nullable=False)
    start_date = Column(Integer, default=int(time.time()))
    end_date = Column(Integer, nullable=True)
    is_completed = Column(Boolean, default=False)
    total_checkins = Column(Integer, default=0)
    missed_days = Column(Integer, default=0)
    penalty_exp = Column(Integer, default=0)

    user = relationship("User", back_populates="challenges")
    challenge = relationship("Challenge", back_populates="users")


class Checkin(Base):
    __tablename__ = 'checkins'
    __table_args__ = (
        UniqueConstraint('user_id', 'challenge_id', 'checkin_date', name='unique_daily_checkin'),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.user_id', ondelete='CASCADE'), nullable=False)
    challenge_id = Column(Integer, ForeignKey('challenges.id', ondelete='CASCADE'), nullable=False)
    checkin_date = Column(Integer, nullable=False)
    exp_earned = Column(Integer, default=0)
    created_at = Column(Integer, default=int(time.time()))

    user = relationship("User", back_populates="checkins")
    challenge = relationship("Challenge", back_populates="checkins")
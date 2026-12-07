# routers/auth.py
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
import models, auth, database, schemas, dependencies
from config import RATE_LIMIT_REGISTER, RATE_LIMIT_LOGIN
from rate_limit import limiter
from helpers.altcha import create_altcha_challenge, verify_altcha_payload


router = APIRouter(tags=["authentication"])



@router.get("/altcha/challenge")
@limiter.limit(RATE_LIMIT_REGISTER)
def get_altcha_challenge(request: Request):
    return create_altcha_challenge()


@router.post("/register")
@limiter.limit(RATE_LIMIT_REGISTER)
def register_user(
    request: Request,
    user_in: schemas.UserRegister,
    db: Session = Depends(database.get_db)
):
    if not verify_altcha_payload(user_in.altcha_payload):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Bot verification failed. Please complete the verification check and try again.",
        )

    existing_user = db.query(models.User).filter(models.User.email == user_in.email).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="Email already registered")

    hashed_pwd = auth.get_password_hash(user_in.password)
    new_user = models.User(
        email=user_in.email,
        name=user_in.name,
        hashed_password=hashed_pwd,
        applicant_organisation=user_in.applicant_organisation or "University of Sussex"
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    # Check for pending team invitations and automatically accept them
    pending_invitations = db.query(models.TeamInvitation).filter(
        models.TeamInvitation.email == user_in.email,
        models.TeamInvitation.status == "PENDING"
    ).all()

    for invitation in pending_invitations:
        team = db.query(models.Team).filter(models.Team.id == invitation.team_id).first()
        if team and new_user not in team.members:
            team.members.append(new_user)
            db.commit()
            if invitation.is_admin:
                stmt = (
                    models.user_teams.update()
                    .where(
                        (models.user_teams.c.user_id == new_user.id) & 
                        (models.user_teams.c.team_id == team.id)
                    )
                    .values(is_team_admin=True)
                )
                db.execute(stmt)
                db.commit()
        invitation.status = "ACCEPTED"
        db.commit()

    # Always ensure user is automatically enrolled in the Sandbox team
    sandbox_team = db.query(models.Team).filter(
        (models.Team.is_sandbox == True) | (models.Team.name == "Sandbox")
    ).first()
    if sandbox_team:
        link_exists = db.query(models.user_teams).filter(
            models.user_teams.c.user_id == new_user.id,
            models.user_teams.c.team_id == sandbox_team.id
        ).first()
        if not link_exists:
            stmt = models.user_teams.insert().values(
                user_id=new_user.id,
                team_id=sandbox_team.id,
                is_team_admin=False
            )
            db.execute(stmt)
            db.commit()

    db.refresh(new_user)
    user_team_links = db.query(models.user_teams).filter_by(user_id=new_user.id).all()
    team_admin_map = {link.team_id: link.is_team_admin for link in user_team_links}

    access_token = auth.create_access_token(
        data={"sub": new_user.email, "user_id": new_user.id}
    )
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": new_user.id,
            "name": new_user.name,
            "email": new_user.email,
            "applicant_organisation": new_user.applicant_organisation,
            "is_admin": bool(getattr(new_user, 'is_admin', False)),
            "teams": [
                {
                    "id": t.id,
                    "name": t.name,
                    "is_sandbox": bool(getattr(t, 'is_sandbox', False) or (t.name and t.name.lower() == 'sandbox')),
                    "is_team_admin": False if (getattr(t, 'is_sandbox', False) or (t.name and t.name.lower() == 'sandbox')) else bool(team_admin_map.get(t.id, False))
                }
                for t in new_user.teams
            ]
        }
    }


@router.post("/token")
@limiter.limit(RATE_LIMIT_LOGIN)
def login_for_access_token(
        request: Request,
        form_data: OAuth2PasswordRequestForm = Depends(),
        db: Session = Depends(database.get_db)
):
    user = db.query(models.User).filter(models.User.email == form_data.username).first()
    if not user or not auth.verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Ensure user has Sandbox team membership
    sandbox_team = db.query(models.Team).filter(
        (models.Team.is_sandbox == True) | (models.Team.name == "Sandbox")
    ).first()
    if sandbox_team:
        link_exists = db.query(models.user_teams).filter(
            models.user_teams.c.user_id == user.id,
            models.user_teams.c.team_id == sandbox_team.id
        ).first()
        if not link_exists:
            stmt = models.user_teams.insert().values(
                user_id=user.id,
                team_id=sandbox_team.id,
                is_team_admin=False
            )
            db.execute(stmt)
            db.commit()
            db.refresh(user)

    # Query the association table directly to get the team roles
    user_team_links = db.query(models.user_teams).filter_by(user_id=user.id).all()
    team_admin_map = {link.team_id: link.is_team_admin for link in user_team_links}

    # Include both user and team context in the token
    access_token = auth.create_access_token(
        data={"sub": user.email, "user_id": user.id}
    )
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "applicant_organisation": user.applicant_organisation,
            "is_admin": bool(getattr(user, 'is_admin', False)),
            "teams": [
                {
                    "id": t.id,
                    "name": t.name,
                    "is_sandbox": bool(getattr(t, 'is_sandbox', False) or (t.name and t.name.lower() == 'sandbox')),
                    "is_team_admin": False if (getattr(t, 'is_sandbox', False) or (t.name and t.name.lower() == 'sandbox')) else bool(team_admin_map.get(t.id, False))
                }
                for t in user.teams
            ]
        }
    }


@router.put("/me/password")
def change_own_password(
    payload: schemas.ChangePasswordRequest,
    current_user: models.User = Depends(dependencies.get_current_user),
    db: Session = Depends(database.get_db)
):
    """
    Allows logged-in users to update their own password.
    """
    if not auth.verify_password(payload.old_password, current_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect"
        )

    current_user.hashed_password = auth.get_password_hash(payload.new_password)
    db.commit()
    return {"message": "Password successfully changed"}


@router.get("/users/me")
def read_users_me(
    current_user: models.User = Depends(dependencies.get_current_user),
    db: Session = Depends(database.get_db),
):
    """Returns the currently authenticated user's profile, admin status, and teams."""
    # Ensure user has Sandbox team membership
    sandbox_team = db.query(models.Team).filter(
        (models.Team.is_sandbox == True) | (models.Team.name == "Sandbox")
    ).first()
    if sandbox_team:
        link_exists = db.query(models.user_teams).filter(
            models.user_teams.c.user_id == current_user.id,
            models.user_teams.c.team_id == sandbox_team.id
        ).first()
        if not link_exists:
            stmt = models.user_teams.insert().values(
                user_id=current_user.id,
                team_id=sandbox_team.id,
                is_team_admin=False
            )
            db.execute(stmt)
            db.commit()
            db.refresh(current_user)

    user_team_links = db.query(models.user_teams).filter_by(user_id=current_user.id).all()
    team_admin_map = {link.team_id: link.is_team_admin for link in user_team_links}
    return {
        "id": current_user.id,
        "name": current_user.name,
        "email": current_user.email,
        "applicant_organisation": current_user.applicant_organisation,
        "is_admin": bool(getattr(current_user, "is_admin", False)),
        "teams": [
            {
                "id": t.id,
                "name": t.name,
                "is_sandbox": bool(getattr(t, 'is_sandbox', False) or (t.name and t.name.lower() == 'sandbox')),
                "is_team_admin": False if (getattr(t, 'is_sandbox', False) or (t.name and t.name.lower() == 'sandbox')) else bool(team_admin_map.get(t.id, False)),
            }
            for t in current_user.teams
        ],
    }
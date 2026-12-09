from fastapi import APIRouter, Body, Depends, HTTPException
from typing import List, Optional
from sqlalchemy.orm import Session, selectinload
import httpx
import schemas
import crud
import models
from database import get_db
from dependencies import get_current_user, check_sandbox_team, enforce_non_sandbox
import traceback

router = APIRouter(
    prefix="/publications",
    tags=["Publications"]
)


@router.get("/", response_model=List[schemas.Publication])
def read_all_publications(
        skip: int = 0,
        limit: int = 100,
        db: Session = Depends(get_db)
):
    print("\n" + "=" * 40)
    print("📥 RECEIVED GET: ALL PUBLICATIONS (PUBLIC)")
    print("=" * 40 + "\n")

    # Fetch publications and eager-load the linked collections
    publications = db.query(models.Publication).options(
        selectinload(models.Publication.datasets),
        selectinload(models.Publication.projects)
    ).offset(skip).limit(limit).all()

    return publications

@router.delete("/{publication_id}")
def delete_publication(
        publication_id: int,
        db: Session = Depends(get_db),
        current_user: models.User = Depends(get_current_user)
):
    db_publication = db.query(models.Publication).filter(models.Publication.id == publication_id).first()

    if not db_publication:
        raise HTTPException(status_code=404, detail="Publication not found")

    enforce_non_sandbox(db, db_publication.team_id, "Deleting publications")

    try:
        linked_dataset_ids = [
            row[0] for row in db.query(models.PublicationHasDataset.dataset_id)
            .filter(models.PublicationHasDataset.publication_id == publication_id)
            .all()
        ]
        db.delete(db_publication)
        db.flush()
        for ds_id in linked_dataset_ids:
            ds = crud.get_dataset(db, dataset_id=ds_id)
            if ds:
                crud.sync_dataset_publication_metadata(db, ds)
        db.commit()
        return {"message": "Publication successfully deleted"}
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Failed to delete publication: {str(e)}"
        )


def check_is_team_member(db: Session, user_id: int, team_id: int) -> bool:
    if not user_id or not team_id:
        return False
    if check_sandbox_team(db, team_id):
        return False
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if user and user.is_admin:
        return True
    link = db.query(models.user_teams).filter(
        models.user_teams.c.user_id == user_id,
        models.user_teams.c.team_id == team_id
    ).first()
    return bool(link)


@router.post("/", response_model=schemas.Publication)
def create_publication(
        pub: schemas.PublicationCreate,
        db: Session = Depends(get_db),
        current_user: models.User = Depends(get_current_user)
):
    print("\n" + "=" * 40)
    print(f"📥 RECEIVED POST: CREATE PUBLICATION")
    print(f"User: {current_user.name} (ID: {current_user.id}) | Team ID: {pub.team_id}")

    enforce_non_sandbox(db, pub.team_id, "Creating publications")

    if not check_is_team_member(db, current_user.id, pub.team_id):
        raise HTTPException(
            status_code=403,
            detail="User must be a member of the active team to post publications."
        )

    # Auto-detect bioRxiv DOIs if journal_name is missing or unknown
    if pub.paper_doi and (pub.paper_doi.startswith("10.1101") or "biorxiv" in (pub.url or "").lower()):
        if not pub.journal_name or pub.journal_name.lower().strip() in ["journal unknown", "unknown journal", "unknown", ""]:
            pub.journal_name = "bioRxiv"

    # Check if publication already exists by DOI
    if pub.paper_doi:
        existing = db.query(models.Publication).filter(models.Publication.paper_doi == pub.paper_doi).first()
        if existing:
            return existing

    try:
        new_publication = crud.create_publication(db=db, pub=pub)
        return new_publication
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Failed to save publication: {str(e)}"
        )


@router.put("/{publication_id}", response_model=schemas.Publication)
def update_publication_endpoint(
        publication_id: int,
        pub_in: schemas.PublicationUpdate,
        db: Session = Depends(get_db),
        current_user: models.User = Depends(get_current_user)
):
    print("\n" + "=" * 40)
    print(f"📥 RECEIVED PUT: UPDATE PUBLICATION #{publication_id}")
    print(f"User: {current_user.name} (ID: {current_user.id})")

    db_pub = crud.get_publication(db, publication_id=publication_id)
    if not db_pub:
        raise HTTPException(status_code=404, detail="Publication not found")

    target_team_id = pub_in.team_id or db_pub.team_id
    enforce_non_sandbox(db, target_team_id, "Updating publications")
    if not check_is_team_member(db, current_user.id, target_team_id):
        raise HTTPException(
            status_code=403,
            detail="User must be a member of the active team to update this publication."
        )

    try:
        updated_pub = crud.update_publication(db=db, db_pub=db_pub, pub_in=pub_in)
        if pub_in.paper_doi is not None or pub_in.url is not None:
            linked_dataset_ids = [
                row[0] for row in db.query(models.PublicationHasDataset.dataset_id)
                .filter(models.PublicationHasDataset.publication_id == publication_id)
                .all()
            ]
            for ds_id in linked_dataset_ids:
                ds = crud.get_dataset(db, dataset_id=ds_id)
                if ds:
                    crud.sync_dataset_publication_metadata(db, ds)
            db.commit()
        return updated_pub
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Failed to update publication: {str(e)}"
        )



@router.get("/team/{team_id}", response_model=List[schemas.Publication])
def read_team_publications(
        team_id: int,
        db: Session = Depends(get_db),
        current_user: models.User = Depends(get_current_user)
):
    pubs = db.query(models.Publication).filter(models.Publication.team_id == team_id).all()
    pubs.sort(key=lambda p: (p.paper_title or "").lower())
    return pubs


@router.get("/{publication_id}", response_model=schemas.Publication)
def read_publication(
        publication_id: int,
        db: Session = Depends(get_db)
    ):
    print("\n" + "=" * 40)
    print(f"📥 RECEIVED GET: PUBLICATION BY ID")
    print(f"Requested Publication ID: {publication_id}")
    print("=" * 40 + "\n")

    # Fetch the publication from the database
    db_publication = crud.get_publication(db, publication_id=publication_id)

    if db_publication is None:
        raise HTTPException(status_code=404, detail="Publication not found")

    return db_publication


@router.post("/{publication_id}/datasets/{dataset_id}", response_model=schemas.PublicationHasDataset)
@router.post("/{publication_id}/datasets/{dataset_id}/", response_model=schemas.PublicationHasDataset, include_in_schema=False)
def link_publication_to_dataset(
        publication_id: int,
        dataset_id: int,
        link_req: Optional[schemas.PublicationDatasetLinkRequest] = Body(default=None),
        db: Session = Depends(get_db),
        current_user: models.User = Depends(get_current_user)
):
    print("\n" + "=" * 40)
    print(f"📥 RECEIVED POST: LINK PUBLICATION TO DATASET")
    print(f"User: {current_user.name} (ID: {current_user.id})")

    pub = crud.get_publication(db, publication_id=publication_id)
    if not pub:
        raise HTTPException(status_code=404, detail="Publication not found")

    dataset = crud.get_dataset(db, dataset_id=dataset_id)
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found")

    target_team_id = dataset.team_id or pub.team_id
    enforce_non_sandbox(db, target_team_id, "Linking publications")
    if not check_is_team_member(db, current_user.id, target_team_id):
        raise HTTPException(
            status_code=403,
            detail="User must be a member of the active team."
        )

    if pub.team_id != dataset.team_id:
        pub.team_id = dataset.team_id
        db.commit()
        db.refresh(pub)

    requested_link_type = link_req.link_type if link_req else models.PublicationHasDataset.LINK_TYPE_USING

    existing_link = crud.get_publication_dataset_link(db, publication_id, dataset_id)
    if existing_link:
        if link_req and existing_link.link_type != requested_link_type:
            existing_link.link_type = requested_link_type
            crud.sync_dataset_publication_metadata(db, dataset)
            db.commit()
            db.refresh(existing_link)
        else:
            crud.sync_dataset_publication_metadata(db, dataset)
            db.commit()
        return existing_link

    try:
        new_link = crud.create_publication_dataset_link(
            db, publication_id, dataset_id, link_type=requested_link_type
        )
        crud.sync_dataset_publication_metadata(db, dataset)
        db.commit()
        db.refresh(new_link)
        return new_link
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Failed to link publication to dataset: {str(e)}"
        )


@router.post("/{publication_id}/projects/{project_id}", response_model=schemas.PublicationHasProject)
@router.post("/{publication_id}/projects/{project_id}/", response_model=schemas.PublicationHasProject, include_in_schema=False)
def link_publication_to_project(
        publication_id: int,
        project_id: int,
        db: Session = Depends(get_db),
        current_user: models.User = Depends(get_current_user)
):
    print("\n" + "=" * 40)
    print(f"📥 RECEIVED POST: LINK PUBLICATION TO PROJECT")
    print(f"User: {current_user.name} (ID: {current_user.id})")

    pub = crud.get_publication(db, publication_id=publication_id)
    if not pub:
        raise HTTPException(status_code=404, detail="Publication not found")

    project = crud.get_project(db, project_id=project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    target_team_id = project.team_id or pub.team_id
    enforce_non_sandbox(db, target_team_id, "Linking publications")
    if not check_is_team_member(db, current_user.id, target_team_id):
        raise HTTPException(
            status_code=403,
            detail="User must be a member of this project's active team."
        )

    if pub.team_id != project.team_id:
        pub.team_id = project.team_id
        db.commit()
        db.refresh(pub)

    existing_link = crud.get_publication_project_link(db, publication_id, project_id)
    if existing_link:
        print("link exists")
        return existing_link

    try:
        new_link = crud.create_publication_project_link(db, publication_id, project_id)
        return new_link
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Failed to link publication to project: {str(e)}"
        )
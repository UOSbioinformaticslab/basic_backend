# crud.py
from sqlalchemy.orm import Session, selectinload
from sqlalchemy.orm.attributes import flag_modified
import models, schemas
import uuid


def update_dataset(db: Session, dataset: schemas.DatasetCreate, user_id: int, team_id: int):
    # Maintains 'datasetid' naming to match your frontend requirement
    db_dataset = models.Dataset(
        **dataset.model_dump(),
        datasetid=f"DS-{uuid.uuid4().hex[:8].upper()}",
        user_id=user_id,
        team_id=team_id
    )
    db.add(db_dataset)
    db.commit()
    db.refresh(db_dataset)
    return db_dataset


def create_project(db: Session, project: schemas.ProjectCreate, user_id: int, team_id: int):
    # Convert schema to dict to allow PID injection if missing
    project_data = project.model_dump()
    dataset_ids = project_data.pop("dataset_ids", None)
    tool_ids = project_data.pop("tool_ids", None)
    publication_ids = project_data.pop("publication_ids", None)

    # Logic to generate a unique pid (Persistent ID)
    # If the grant stub didn't provide a PID, we generate a CRUK-specific one
    if not project_data.get("pid"):
        project_data["pid"] = f"PRJ-{uuid.uuid4().hex[:8].upper()}"

    # Explicitly set authenticated user_id and team_id
    project_data["user_id"] = user_id
    project_data["team_id"] = team_id

    # **project_data now automatically populates the explicit columns defined in models.py
    db_project = models.Project(
        **project_data
    )
    db.add(db_project)
    db.commit()
    db.refresh(db_project)

    if dataset_ids:
        for did in dataset_ids:
            db.add(models.ProjectDataset(project_id=db_project.id, dataset_id=did))

    if tool_ids:
        for tid in tool_ids:
            db.add(models.ToolHasProject(tool_id=tid, project_id=db_project.id))

    if publication_ids:
        for pub_id in publication_ids:
            db.add(models.PublicationHasProject(publication_id=pub_id, project_id=db_project.id))

    db.commit()

    return db.query(models.Project).options(
        selectinload(models.Project.datasets),
        selectinload(models.Project.publications),
        selectinload(models.Project.tools)
    ).filter(models.Project.id == db_project.id).first()

def create_project_dataset_link(db: Session, link: schemas.ProjectDatasetCreate):
    # Create the link in the association table
    db_link = models.ProjectDataset(**link.model_dump())
    db.add(db_link)
    db.commit()
    db.refresh(db_link)
    return db_link


def create_publication(db: Session, pub: schemas.PublicationCreate):
    db_publication = models.Publication(

        paper_title=pub.paper_title,
        authors=pub.authors,
        year_of_publication=pub.year_of_publication,
        paper_doi=pub.paper_doi,
        journal_name=pub.journal_name,
        abstract=pub.abstract,
        url=pub.url,
        team_id=pub.team_id
    )
    db.add(db_publication)
    db.commit()
    db.refresh(db_publication)
    return db_publication


def update_publication(db: Session, db_pub: models.Publication, pub_in: schemas.PublicationUpdate):
    update_data = pub_in.dict(exclude_unset=True) if hasattr(pub_in, 'dict') else pub_in.model_dump(exclude_unset=True)
    for key, val in update_data.items():
        setattr(db_pub, key, val)
    db.commit()
    db.refresh(db_pub)
    return db_pub



def link_publication_to_project(db: Session, publication_id: str, project_id: str):
    db_link = models.PublicationHasProject(
        publication_id=publication_id,
        project_id=project_id
    )
    db.add(db_link)
    db.commit()
    db.refresh(db_link)
    return db_link
def link_publication_to_dataset(db: Session, publication_id: str, dataset_id: str, link_type: str = "USING"):
    normalized_type = link_type if link_type in models.PublicationHasDataset.VALID_LINK_TYPES else models.PublicationHasDataset.LINK_TYPE_USING
    db_link = models.PublicationHasDataset(
        publication_id=publication_id,
        dataset_id=dataset_id,
        link_type=normalized_type
    )
    db.add(db_link)
    db.commit()
    db.refresh(db_link)
    return db_link

from sqlalchemy.orm import Session
import models

def get_publication(db: Session, publication_id: int):
    return db.query(models.Publication).options(
        selectinload(models.Publication.datasets),
        selectinload(models.Publication.projects)
    ).filter(models.Publication.id == publication_id).first()


# --- Getters for validation ---
def get_dataset(db: Session, dataset_id: int):
    return db.query(models.Dataset).filter(models.Dataset.id == dataset_id).first()

def get_project(db: Session, project_id: int):
    return db.query(models.Project).filter(models.Project.id == project_id).first()

# --- Link Creators ---
def create_publication_dataset_link(db: Session, publication_id: int, dataset_id: int, link_type: str = "USING"):
    normalized_type = link_type if link_type in models.PublicationHasDataset.VALID_LINK_TYPES else models.PublicationHasDataset.LINK_TYPE_USING
    db_link = models.PublicationHasDataset(
        publication_id=publication_id,
        dataset_id=dataset_id,
        link_type=normalized_type
    )
    db.add(db_link)
    db.commit()
    db.refresh(db_link)
    return db_link


def sync_dataset_publication_metadata(db: Session, db_dataset: models.Dataset) -> None:
    """
    Regenerate enrichmentAndLinkage.publicationUsingDataset and publicationAboutDataset
    on the dataset's metadata blobs from its PublicationHasDataset links.
    """
    if not db_dataset:
        return

    rows = (
        db.query(models.PublicationHasDataset, models.Publication)
        .join(models.Publication, models.Publication.id == models.PublicationHasDataset.publication_id)
        .filter(models.PublicationHasDataset.dataset_id == db_dataset.id)
        .all()
    )

    using_dois = []
    about_dois = []
    seen_using = set()
    seen_about = set()

    for link, pub in rows:
        ref = (pub.paper_doi or pub.url or "").strip()
        if not ref:
            continue
        ltype = (link.link_type or models.PublicationHasDataset.LINK_TYPE_USING).upper()
        if ltype == models.PublicationHasDataset.LINK_TYPE_USING and ref not in seen_using:
            seen_using.add(ref)
            using_dois.append(ref)
        elif ltype == models.PublicationHasDataset.LINK_TYPE_ABOUT and ref not in seen_about:
            seen_about.add(ref)
            about_dois.append(ref)

    _update_enrichment_fields(db_dataset, {
        "publicationUsingDataset": using_dois if using_dois else None,
        "publicationAboutDataset": about_dois if about_dois else None,
    })


def _update_enrichment_fields(db_dataset: models.Dataset, updates: dict) -> None:
    """Apply enrichmentAndLinkage field updates to active and draft metadata blobs."""
    def _apply_to_blob(blob: dict) -> dict:
        updated = dict(blob)
        enrichment = dict(updated.get("enrichmentAndLinkage") or {})
        enrichment.update(updates)
        updated["enrichmentAndLinkage"] = enrichment
        return updated

    if isinstance(db_dataset.metadata_blob, dict) and (db_dataset.active or db_dataset.metadata_blob):
        db_dataset.metadata_blob = _apply_to_blob(db_dataset.metadata_blob)
        flag_modified(db_dataset, "metadata_blob")

    if isinstance(db_dataset.draft_metadata_blob, dict):
        db_dataset.draft_metadata_blob = _apply_to_blob(db_dataset.draft_metadata_blob)
        flag_modified(db_dataset, "draft_metadata_blob")


def sync_dataset_tool_metadata(db: Session, db_dataset: models.Dataset) -> None:
    """
    Regenerate enrichmentAndLinkage.tools on the dataset's metadata blobs
    from its ToolHasDataset links.
    """
    if not db_dataset:
        return

    rows = (
        db.query(models.Tool)
        .join(models.ToolHasDataset, models.Tool.id == models.ToolHasDataset.tool_id)
        .filter(models.ToolHasDataset.dataset_id == db_dataset.id)
        .all()
    )

    tool_urls = []
    seen = set()
    for tool in rows:
        url = (tool.url or "").strip()
        if url and url not in seen:
            seen.add(url)
            tool_urls.append(url)

    _update_enrichment_fields(db_dataset, {
        "tools": tool_urls if tool_urls else None,
    })


def _sync_datasets_tools(db: Session, dataset_ids: set) -> None:
    for ds_id in dataset_ids:
        ds = get_dataset(db, dataset_id=ds_id)
        if ds:
            sync_dataset_tool_metadata(db, ds)

def create_publication_project_link(db: Session, publication_id: int, project_id: int):
    db_link = models.PublicationHasProject(
        publication_id=publication_id,
        project_id=project_id
    )
    db.add(db_link)
    db.commit()
    db.refresh(db_link)
    return db_link

def get_publication_dataset_link(db: Session, publication_id: int, dataset_id: int):
    return db.query(models.PublicationHasDataset).filter(
        models.PublicationHasDataset.publication_id == publication_id,
        models.PublicationHasDataset.dataset_id == dataset_id
    ).first()

def get_publication_project_link(db: Session, publication_id: int, project_id: int):
    return db.query(models.PublicationHasProject).filter(
        models.PublicationHasProject.publication_id == publication_id,
        models.PublicationHasProject.project_id == project_id
    ).first()


# --- Tool CRUD Functions ---
def get_tool(db: Session, tool_id: int):
    return db.query(models.Tool).options(
        selectinload(models.Tool.datasets),
        selectinload(models.Tool.projects)
    ).filter(models.Tool.id == tool_id).first()


def get_tools(db: Session, skip: int = 0, limit: int = 100):
    return db.query(models.Tool).options(
        selectinload(models.Tool.datasets),
        selectinload(models.Tool.projects)
    ).offset(skip).limit(limit).all()


def create_tool(db: Session, tool_in: schemas.ToolCreate, user_id: int):
    dumped = tool_in.dict(exclude_unset=True) if hasattr(tool_in, 'dict') else tool_in.model_dump(exclude_unset=True)
    linked_datasets = dumped.pop('linked_datasets', [])
    linked_projects = dumped.pop('linked_projects', [])
    
    db_tool = models.Tool(
        **dumped,
        user_id=user_id
    )
    db.add(db_tool)
    db.flush()
    
    for ds_id in linked_datasets:
        db.add(models.ToolHasDataset(tool_id=db_tool.id, dataset_id=ds_id))
        
    for proj_id in linked_projects:
        db.add(models.ToolHasProject(tool_id=db_tool.id, project_id=proj_id))
        
    db.flush()
    if linked_datasets:
        _sync_datasets_tools(db, set(linked_datasets))
    db.commit()
    db.refresh(db_tool)
    return db_tool


def update_tool(db: Session, db_tool: models.Tool, tool_in: schemas.ToolCreate):
    dumped = tool_in.dict(exclude_unset=True) if hasattr(tool_in, 'dict') else tool_in.model_dump(exclude_unset=True)
    linked_datasets = dumped.pop('linked_datasets', None)
    linked_projects = dumped.pop('linked_projects', None)

    affected_dataset_ids = {
        row[0] for row in db.query(models.ToolHasDataset.dataset_id)
        .filter(models.ToolHasDataset.tool_id == db_tool.id)
        .all()
    }
    
    for key, value in dumped.items():
        setattr(db_tool, key, value)
        
    if linked_datasets is not None:
        db.query(models.ToolHasDataset).filter(models.ToolHasDataset.tool_id == db_tool.id).delete()
        for ds_id in linked_datasets:
            db.add(models.ToolHasDataset(tool_id=db_tool.id, dataset_id=ds_id))
            affected_dataset_ids.add(ds_id)
            
    if linked_projects is not None:
        db.query(models.ToolHasProject).filter(models.ToolHasProject.tool_id == db_tool.id).delete()
        for proj_id in linked_projects:
            db.add(models.ToolHasProject(tool_id=db_tool.id, project_id=proj_id))
    
    db.flush()
    if affected_dataset_ids:
        _sync_datasets_tools(db, affected_dataset_ids)
    db.commit()
    db.refresh(db_tool)
    return db_tool


def delete_tool(db: Session, db_tool: models.Tool):
    affected_dataset_ids = {
        row[0] for row in db.query(models.ToolHasDataset.dataset_id)
        .filter(models.ToolHasDataset.tool_id == db_tool.id)
        .all()
    }
    db.delete(db_tool)
    db.flush()
    if affected_dataset_ids:
        _sync_datasets_tools(db, affected_dataset_ids)
    db.commit()
    return True
# crud.py
from sqlalchemy.orm import Session, selectinload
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
def link_publication_to_dataset(db: Session, publication_id: str, dataset_id: str):
    db_link = models.PublicationHasDataset(
        publication_id=publication_id,
        dataset_id=dataset_id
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
def create_publication_dataset_link(db: Session, publication_id: int, dataset_id: int):
    db_link = models.PublicationHasDataset(
        publication_id=publication_id,
        dataset_id=dataset_id
    )
    db.add(db_link)
    db.commit()
    db.refresh(db_link)
    return db_link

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
        
    db.commit()
    db.refresh(db_tool)
    return db_tool


def update_tool(db: Session, db_tool: models.Tool, tool_in: schemas.ToolCreate):
    dumped = tool_in.dict(exclude_unset=True) if hasattr(tool_in, 'dict') else tool_in.model_dump(exclude_unset=True)
    linked_datasets = dumped.pop('linked_datasets', None)
    linked_projects = dumped.pop('linked_projects', None)
    
    for key, value in dumped.items():
        setattr(db_tool, key, value)
        
    if linked_datasets is not None:
        db.query(models.ToolHasDataset).filter(models.ToolHasDataset.tool_id == db_tool.id).delete()
        for ds_id in linked_datasets:
            db.add(models.ToolHasDataset(tool_id=db_tool.id, dataset_id=ds_id))
            
    if linked_projects is not None:
        db.query(models.ToolHasProject).filter(models.ToolHasProject.tool_id == db_tool.id).delete()
        for proj_id in linked_projects:
            db.add(models.ToolHasProject(tool_id=db_tool.id, project_id=proj_id))
    
    db.commit()
    db.refresh(db_tool)
    return db_tool


def delete_tool(db: Session, db_tool: models.Tool):
    db.delete(db_tool)
    db.commit()
    return True
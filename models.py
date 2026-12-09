# models.py
from sqlalchemy import UniqueConstraint, Table, Column, Integer, String, JSON, DateTime, ForeignKey, Boolean
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
from database import Base

# Association table for Many-to-Many
user_teams = Table(
    "user_teams",
    Base.metadata,
    Column("user_id", Integer, ForeignKey("users.id"), primary_key=True),
    Column("team_id", Integer, ForeignKey("teams.id"), primary_key=True),
    Column("is_team_admin", Boolean, default=False),
)

class ProjectDataset(Base):
    __tablename__ = "project_datasets"
    id = Column(Integer, primary_key=True, index=True)

    # Linked via internal row IDs
    project_id = Column(Integer, ForeignKey("projects.id"))
    dataset_id = Column(Integer, ForeignKey("datasets.id"))

    # Modernized timestamps for Python 3.13
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime,
                        default=lambda: datetime.now(timezone.utc),
                        onupdate=lambda: datetime.now(timezone.utc))

    project = relationship("Project", back_populates="project_datasets")
    dataset = relationship("Dataset", back_populates="project_datasets")

    # Prevent duplicate links
    __table_args__ = (UniqueConstraint('project_id', 'dataset_id', name='_project_dataset_uc'),)

class Team(Base):
    __tablename__ = "teams"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String)
    notification_email = Column(String, nullable=True)
    hdr_gateway_email = Column(String, nullable=True)
    introduction = Column(String, nullable=True)
    url = Column(String, nullable=True)
    is_sandbox = Column(Boolean, default=False)
    datasets = relationship("Dataset", back_populates="team")
    members = relationship("User", secondary=user_teams, back_populates="teams")
    projects = relationship("Project", back_populates="team")
    invitations = relationship("TeamInvitation", back_populates="team", cascade="all, delete-orphan")

class TeamInvitation(Base):
    __tablename__ = "team_invitations"
    id = Column(Integer, primary_key=True, index=True)
    team_id = Column(Integer, ForeignKey("teams.id"))
    email = Column(String, index=True)
    status = Column(String, default="PENDING") # PENDING, ACCEPTED, REJECTED
    is_admin = Column(Boolean, default=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    team = relationship("Team", back_populates="invitations")

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True)
    name = Column(String)
    hashed_password = Column(String)  # For secure storage
    is_admin = Column(Boolean, default=False)
    applicant_organisation = Column(String)

    # Relationships to easily access team, dataset, and project data
    teams = relationship("Team", secondary=user_teams, back_populates="members")
    datasets = relationship("Dataset", back_populates="user")
    projects = relationship("Project", back_populates="user")




class Dataset(Base):
    __tablename__ = "datasets"

    STATUS_ACTIVE = 'ACTIVE'
    STATUS_DRAFT = 'DRAFT'
    STATUS_ARCHIVED = 'ARCHIVED'

    id = Column(Integer, primary_key=True, index=True)
    datasetid = Column(String, unique=True)  # e.g. CRUK_001
    metadata_blob = Column(JSON)  # The live/active React form data
    draft_metadata_blob = Column(JSON, nullable=True)  # Working draft edits
    active = Column(Boolean, default=False)  # True = Active/Published, False = Draft
    status = Column(String, default="DRAFT")
    user_id = Column(Integer, ForeignKey("users.id"))
    team_id = Column(Integer, ForeignKey("teams.id"))
    created_at = Column(DateTime, default=datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=datetime.now(timezone.utc), onupdate=datetime.utcnow)
    user = relationship("User", back_populates="datasets")
    team = relationship("Team", back_populates="datasets")
    project_datasets = relationship("ProjectDataset", back_populates="dataset")
    projects = relationship("Project", secondary="project_datasets", primaryjoin="Dataset.id==ProjectDataset.dataset_id", secondaryjoin="Project.id==ProjectDataset.project_id", viewonly=True)
    publications = relationship("Publication", secondary="publication_has_dataset", back_populates="datasets", overlaps="publication_links,dataset_links")
    publication_links = relationship("PublicationHasDataset", back_populates="dataset", cascade="all, delete-orphan", overlaps="publications,datasets")
    tools = relationship("Tool", secondary="tool_has_dataset", back_populates="datasets")

    @property
    def computed_title(self) -> str:
        if isinstance(self.metadata_blob, dict):
            summary = self.metadata_blob.get("summary", {})
            if isinstance(summary, dict):
                return summary.get("title", f"Dataset {self.id}")
        return f"Dataset {self.id}"

class Project(Base):
    __tablename__ = "projects"

    STATUS_ACTIVE = 'ACTIVE'
    STATUS_DRAFT = 'DRAFT'
    STATUS_ARCHIVED = 'ARCHIVED'

    id = Column(Integer, primary_key=True, index=True)

    # Specific columns to match the HDRUK/PHP $fillable structure
    pid = Column(String, unique=True, index=True)
    version = Column(String)
    project_grant_name = Column(String)
    lead_researcher = Column(String)
    lead_research_institute = Column(String)
    grant_numbers = Column(String)
    project_grant_start_date = Column(String)  # Stored as string for frontend flexibility
    project_grant_end_date = Column(String)
    project_grant_scope = Column(String)

    # Metadata blob for catch-all React form storage
    metadata_blob = Column(JSON)
    status = Column(String, default="DRAFT")

    user_id = Column(Integer, ForeignKey("users.id"))
    team_id = Column(Integer, ForeignKey("teams.id"))

    # Timestamps for record lifecycle management
    created_at = Column(DateTime, default=datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=datetime.now(timezone.utc), onupdate=datetime.now(timezone.utc))

    user = relationship("User", back_populates="projects")
    team = relationship("Team", back_populates="projects")
    project_datasets = relationship("ProjectDataset", back_populates="project")
    datasets = relationship("Dataset", secondary="project_datasets", primaryjoin="Project.id==ProjectDataset.project_id", secondaryjoin="Dataset.id==ProjectDataset.dataset_id", viewonly=True)
    publications = relationship("Publication", secondary="publication_has_project", back_populates="projects")
    tools = relationship("Tool", secondary="tool_has_project", back_populates="projects")

class CancerTermMapping(Base):
    __tablename__ = "cancer_term_mappings"

    id = Column(Integer, primary_key=True, index=True)
    topography = Column(String, index=True)
    histology = Column(String, index=True)
    associated_terms = Column(JSON)

class SnomedFilter(Base):
    __tablename__ = "snomed_filters"
    __table_args__ = {"extend_existing": True}

    id = Column(Integer, primary_key=True, index=True)
    snomed_descriptor = Column(String, unique=True, index=True, nullable=False)
    icdo_code = Column(String, unique=False, index=False, nullable=False)
    topography = Column(String, unique=False, index=False, nullable=False)
    filter_code = Column(String, unique=False, index=False, nullable=False)

class Filter(Base):
    __tablename__ = "filters"
    __table_args__ = {"extend_existing": True}

    id = Column(String, primary_key=True, index=True)
    label = Column(String, index=True)
    category = Column(String)
    primaryGroup = Column(String)
    description = Column(String)
    parentId = Column(String, nullable=True)
    path = Column(JSON)

class CancerTermIdMapping(Base):
    __tablename__ = "cancer_term_id_mappings"
    __table_args__ = {"extend_existing": True}

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    topography_id = Column(String, index=True)
    histology_id = Column(String, index=True)
    topography_label = Column(String)
    histology_label = Column(String)
    extra_filter_ids = Column(JSON)

class Publication(Base):
    __tablename__ = "publications"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    paper_title = Column(String)
    authors = Column(JSON)
    year_of_publication = Column(String)
    paper_doi = Column(String, unique=True, index=True)
    journal_name = Column(String)
    abstract = Column(String)
    url = Column(String)
    team_id = Column(Integer, ForeignKey("teams.id"))
    datasets = relationship("Dataset", secondary="publication_has_dataset", back_populates="publications", overlaps="publication_links,dataset_links")
    dataset_links = relationship("PublicationHasDataset", back_populates="publication", cascade="all, delete-orphan", overlaps="publications,datasets")
    projects = relationship("Project", secondary="publication_has_project", back_populates="publications")
    tools = relationship("Tool", secondary="publication_has_tool", back_populates="publications")

class PublicationHasDataset(Base):
    __tablename__ = "publication_has_dataset"

    LINK_TYPE_USING = "USING"
    LINK_TYPE_ABOUT = "ABOUT"
    LINK_TYPE_UNKNOWN = "UNKNOWN"
    VALID_LINK_TYPES = (LINK_TYPE_USING, LINK_TYPE_ABOUT, LINK_TYPE_UNKNOWN)

    publication_id = Column(Integer, ForeignKey("publications.id", ondelete="CASCADE"), primary_key=True)
    dataset_id = Column(Integer, ForeignKey("datasets.id", ondelete="CASCADE"), primary_key=True)
    link_type = Column(String, nullable=False, default=LINK_TYPE_USING, server_default=LINK_TYPE_USING)

    publication = relationship("Publication", back_populates="dataset_links", overlaps="datasets,publications")
    dataset = relationship("Dataset", back_populates="publication_links", overlaps="datasets,publications")

class PublicationHasProject(Base):
    __tablename__ = "publication_has_project"

    publication_id = Column(Integer, ForeignKey("publications.id", ondelete="CASCADE"), primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)

class ToolHasDataset(Base):
    __tablename__ = "tool_has_dataset"
    tool_id = Column(Integer, ForeignKey("tools.id", ondelete="CASCADE"), primary_key=True)
    dataset_id = Column(Integer, ForeignKey("datasets.id", ondelete="CASCADE"), primary_key=True)

class ToolHasProject(Base):
    __tablename__ = "tool_has_project"
    tool_id = Column(Integer, ForeignKey("tools.id", ondelete="CASCADE"), primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)

class PublicationHasTool(Base):
    __tablename__ = "publication_has_tool"
    publication_id = Column(Integer, ForeignKey("publications.id", ondelete="CASCADE"), primary_key=True)
    tool_id = Column(Integer, ForeignKey("tools.id", ondelete="CASCADE"), primary_key=True)

class Tool(Base):
    __tablename__ = "tools"

    STATUS_ACTIVE = 'ACTIVE'
    STATUS_DRAFT = 'DRAFT'
    STATUS_ARCHIVED = 'ARCHIVED'

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    url = Column(String, nullable=True)
    description = Column(String, nullable=True)
    results_insights = Column(String, nullable=True)
    license = Column(String, nullable=True)
    tech_stack = Column(JSON, nullable=True)
    category_id = Column(Integer, nullable=True)
    enabled = Column(Boolean, default=True)
    associated_authors = Column(JSON, nullable=True)
    contact_address = Column(String, nullable=True)
    any_dataset = Column(Boolean, default=False)
    status = Column(String, default="DRAFT")

    user_id = Column(Integer, ForeignKey("users.id"))
    team_id = Column(Integer, ForeignKey("teams.id"))

    user = relationship("User")
    team = relationship("Team")
    
    datasets = relationship("Dataset", secondary="tool_has_dataset", back_populates="tools")
    projects = relationship("Project", secondary="tool_has_project", back_populates="tools")
    publications = relationship("Publication", secondary="publication_has_tool", back_populates="tools")

    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

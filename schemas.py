from pydantic import BaseModel, EmailStr
from typing import Optional, List, Dict, Any, Union, Literal
from datetime import datetime

LinkTypeEnum = Literal["USING", "ABOUT", "UNKNOWN"]

class PublicationLinkInput(BaseModel):
    publication_id: int
    link_type: LinkTypeEnum = "USING"

class RecommendFiltersRequest(BaseModel):
    metadata: Optional[Any] = None
    dataset_id: Optional[Union[int, str]] = None


class SnomedFilterResponse(BaseModel):
    id: int
    snomed_descriptor: str
    icdo_code: str
    topography: str
    filter_code: str

    class Config:
        from_attributes = True

class CancerTermMappingCreate(BaseModel):
    topography: str
    histology: str
    associated_terms: List[dict[str, Any]]

class CancerTermMappingResponse(CancerTermMappingCreate):
    id: int

    class Config:
        from_attributes = True  # Allows Pydantic to read SQLAlchemy models

class LookupRequest(BaseModel):
    topographies: Optional[List[str]] = []
    histologies: Optional[List[str]] = []
    topography_ids: Optional[List[str]] = []
    histology_ids: Optional[List[str]] = []

# --- Dataset Schemas (Unchanged - Keeping datasetid flatcase) ---
class DatasetBase(BaseModel):
    metadata_blob: dict
    draft_metadata_blob: Optional[dict] = None
    active: Optional[bool] = False
    team_id: Optional[int] = None
    status: Optional[str] = "DRAFT"
    unpublish: Optional[bool] = False
    project_ids: Optional[List[int]] = None
    tool_ids: Optional[List[int]] = None
    publication_ids: Optional[List[int]] = None
    publication_links: Optional[List[PublicationLinkInput]] = None


class DatasetCreate(DatasetBase):
    user_id: int
    team_id: int


class ToolSimpleResponse(BaseModel):
    id: int
    name: str
    url: Optional[str] = None
    description: Optional[str] = None
    results_insights: Optional[str] = None
    license: Optional[str] = None
    tech_stack: Optional[Any] = None
    category_id: Optional[int] = None
    enabled: bool = True
    associated_authors: Optional[Any] = None
    contact_address: Optional[str] = None
    any_dataset: bool = False
    status: str = "DRAFT"
    team_id: Optional[int] = None

    class Config:
        from_attributes = True

class PublicationSimpleResponse(BaseModel):
    id: int
    paper_title: str
    year_of_publication: Optional[str] = None
    paper_doi: Optional[str] = None
    journal_name: Optional[str] = None
    url: Optional[str] = None
    authors: Optional[List[Any]] = []
    link_type: str = "USING"

    class Config:
        from_attributes = True

class ProjectSimpleResponse(BaseModel):
    id: int
    pid: Optional[str] = None
    project_grant_name: Optional[str] = None
    lead_researcher: Optional[str] = None
    lead_research_institute: Optional[str] = None
    grant_numbers: Optional[str] = None
    project_grant_start_date: Optional[str] = None
    project_grant_end_date: Optional[str] = None
    project_grant_scope: Optional[str] = None
    status: Optional[str] = "DRAFT"

    class Config:
        from_attributes = True

class DatasetResponse(DatasetBase):
    id: int
    datasetid: str
    active: bool = False
    has_draft: bool = False
    created_at: datetime
    team_name: Optional[str] = None
    projects: List[ProjectSimpleResponse] = []
    publications: List[PublicationSimpleResponse] = []
    tools: List[ToolSimpleResponse] = []

    class Config:
        from_attributes = True

class DatasetSimpleResponse(BaseModel):
    id: int
    datasetid: Optional[str] = None
    computed_title: str #this is drawn from the @property in models.py
    active: bool = False
    has_draft: bool = False

    class Config:
        from_attributes = True

# --- User & Team Schemas ---
class TeamResponse(BaseModel):
    id: int
    name: str
    notification_email: Optional[str] = None
    hdr_gateway_email: Optional[str] = None
    introduction: Optional[str] = None
    url: Optional[str] = None
    is_sandbox: bool = False

    class Config:
        from_attributes = True

class TeamUpdate(BaseModel):
    name: Optional[str] = None
    introduction: Optional[str] = None
    notification_email: Optional[str] = None
    hdr_gateway_email: Optional[str] = None
    url: Optional[str] = None

class TeamInvitationCreate(BaseModel):
    email: str
    is_admin: bool = False

class TeamInvitationResponse(BaseModel):
    id: int
    team_id: int
    email: str
    status: str
    is_admin: bool = False
    team: Optional[TeamResponse] = None

    class Config:
        from_attributes = True

class UserCreate(BaseModel):
    email: EmailStr
    name: str
    password: str
    applicant_organisation: Optional[str] = "University of Sussex"


class UserRegister(UserCreate):
    altcha_payload: str


class UserResponse(BaseModel):
    id: int
    email: str
    name: Optional[str]
    applicant_organisation: Optional[str] = None

    class Config:
        from_attributes = True

class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str


# --- ENQUIRIES ---

class EnquiryCreate(BaseModel):
    contact_number: Optional[str] = None
    dataset_name: Optional[str] = None
    enquiry_text: str
    consent_given: bool

class EnquiryResponse(BaseModel):
    id: int
    team_id: int
    user_id: int
    dataset_name: Optional[str] = None
    contact_number: Optional[str] = None
    enquiry_text: str
    consent_given: bool
    created_at: datetime

    class Config:
        from_attributes = True

# --- Project Schemas (Updated for HDRUK/PHP Alignment) ---
class ProjectBase(BaseModel):
    # These match the $fillable array in the PHP model
    pid: Optional[str] = None
    version: Optional[str] = None
    project_grant_name: Optional[str] = None
    lead_researcher: Optional[str] = None
    lead_research_institute: Optional[str] = None
    grant_numbers: Optional[str] = None
    project_grant_start_date: Optional[str] = None
    project_grant_end_date: Optional[str] = None
    project_grant_scope: Optional[str] = None

    # Still keeping the blob for extra React-specific form data
    metadata_blob: dict
    team_id: Optional[int] = None
    dataset_ids: Optional[List[int]] = None
    tool_ids: Optional[List[int]] = None
    publication_ids: Optional[List[int]] = None


class ProjectCreate(ProjectBase):
    status: str = "DRAFT"


class ProjectResponse(ProjectBase):
    id: int  # The internal database row number
    status: str
    user_id: Optional[int] = None
    team_id: Optional[int] = None
    created_at: datetime
    updated_at: datetime
    datasets: List[DatasetSimpleResponse] = []
    publications: List[PublicationSimpleResponse] = []
    tools: List[ToolSimpleResponse] = []

    class Config:
        from_attributes = True

# --- Project-Dataset Link Schemas ---
class ProjectDatasetBase(BaseModel):
    project_id: int
    dataset_id: int

class ProjectDatasetCreate(ProjectDatasetBase):
    pass

class ProjectDatasetResponse(ProjectDatasetBase):
    id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

from pydantic import BaseModel
from typing import List, Dict, Any, Optional

class PublicationBase(BaseModel):
    paper_title: str
    authors: List[Any] = []
    year_of_publication: Optional[str] = None
    paper_doi: Optional[str] = None
    journal_name: Optional[str] = None
    abstract: Optional[str] = None
    url: Optional[str] = None
    team_id: int

class PublicationCreate(PublicationBase):
    pass

class PublicationUpdate(BaseModel):
    paper_title: Optional[str] = None
    authors: Optional[List[Any]] = None
    year_of_publication: Optional[str] = None
    paper_doi: Optional[str] = None
    journal_name: Optional[str] = None
    abstract: Optional[str] = None
    url: Optional[str] = None
    team_id: Optional[int] = None


class Publication(PublicationBase):
    id: int
    datasets: List[DatasetSimpleResponse] = []  # MUST be present
    projects: List[ProjectResponse] = []  # MUST be present
    tools: List[ToolSimpleResponse] = []

    class Config:
        from_attributes = True # Use orm_mode = True if you are on Pydantic v1

class PublicationHasDatasetBase(BaseModel):
    publication_id: int
    dataset_id: int
    link_type: LinkTypeEnum = "USING"

class PublicationDatasetLinkRequest(BaseModel):
    link_type: LinkTypeEnum = "USING"

class PublicationHasDatasetCreate(PublicationHasDatasetBase):
    pass

class PublicationHasDataset(PublicationHasDatasetBase):
    class Config:
        from_attributes = True

class PublicationHasProjectBase(BaseModel):
    publication_id: int
    project_id: int

class PublicationHasProjectCreate(PublicationHasProjectBase):
    pass

class PublicationHasProject(PublicationHasProjectBase):
    class Config:
        from_attributes = True

class DOICreateRequest(BaseModel):
    doi: str
    team_id: int

class ToolBase(BaseModel):
    name: str
    url: Optional[str] = None
    description: Optional[str] = None
    results_insights: Optional[str] = None
    license: Optional[str] = None
    tech_stack: Optional[Any] = None
    category_id: Optional[int] = None
    enabled: bool = True
    associated_authors: Optional[Any] = None
    contact_address: Optional[str] = None
    any_dataset: bool = False
    status: str = "DRAFT"
    team_id: int

class ToolCreate(ToolBase):
    linked_datasets: Optional[List[int]] = []
    linked_projects: Optional[List[int]] = []

class ToolUpdate(BaseModel):
    name: Optional[str] = None
    url: Optional[str] = None
    description: Optional[str] = None
    results_insights: Optional[str] = None
    license: Optional[str] = None
    tech_stack: Optional[Any] = None
    category_id: Optional[int] = None
    enabled: Optional[bool] = None
    associated_authors: Optional[Any] = None
    contact_address: Optional[str] = None
    any_dataset: Optional[bool] = None
    status: Optional[str] = None
    team_id: Optional[int] = None
    linked_datasets: Optional[List[int]] = None
    linked_projects: Optional[List[int]] = None

class ToolResponse(ToolBase):
    id: int
    user_id: Optional[int] = None
    created_at: datetime
    updated_at: datetime
    datasets: List[DatasetSimpleResponse] = []
    projects: List[ProjectResponse] = []

    class Config:
        from_attributes = True

class ToolHasDatasetBase(BaseModel):
    tool_id: int
    dataset_id: int

class ToolHasProjectBase(BaseModel):
    tool_id: int
    project_id: int

class PublicationHasToolBase(BaseModel):
    publication_id: int
    tool_id: int
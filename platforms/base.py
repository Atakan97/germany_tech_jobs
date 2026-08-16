import time
from abc import ABC, abstractmethod
from typing import List
from models import Job
import config

# Base class for all job board fetchers
class BaseFetcher(ABC):
    name: str = "Base"
    enabled: bool = True

    @abstractmethod
    def fetch(self) -> List[Job]:
        pass

    # Helper sleep method to avoid hitting rate limits
    def wait(self, delay: float = config.REQUEST_DELAY) -> None:
        time.sleep(delay)

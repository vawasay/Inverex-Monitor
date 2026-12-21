from app.communication.adapters import InverterAdapter, SimulatedInverterAdapter
from app.core.config import settings
from app.database.repository import SQLiteRepository
from app.services.simulation import SimulationService

repository = SQLiteRepository(settings.database_path)
simulator = SimulationService(repository)
adapter: InverterAdapter = SimulatedInverterAdapter(simulator)

from datetime import date, timedelta

from gtasks.repositories.memory import InMemoryTaskRepository
from gtasks.repositories.registry import RepositoryRegistry
from gtasks.repositories.cache import RemoteTaskCache
from gtasks.services.task_service import TaskService


def create_demo(language, temporary):
    pt = language == 'pt_BR'
    def text(english, portuguese):
        return portuguese if pt else english
    source = 'google:demonstration'
    remote = InMemoryTaskRepository(source)
    sources = [(source, 'alex@example.org', remote)]
    registry = RepositoryRegistry({'local': InMemoryTaskRepository()},
                                  discover_remote=lambda: sources,
                                  cache=RemoteTaskCache(temporary / 'cache.db'))
    service = TaskService(registry)
    service.register_remote(sources)
    for name in (text('Inbox', 'Entrada'), text('Personal', 'Pessoal'), text('Reading', 'Leituras')):
        service.create_list(name)
    trip = service.create_list(text('Weekend trip', 'Viagem de fim de semana'), source)
    service.create_list(text('Work', 'Trabalho'), source)
    service.create_list(text('Shopping', 'Compras'), source)
    stay = service.create_task(trip, text('Choose a place to stay', 'Escolher onde ficar'))
    service.update_task(trip, stay.id, stay.title,
                        text('Compare quiet places near the city center', 'Comparar lugares tranquilos perto do centro'),
                        (date.today() + timedelta(days=2)).isoformat())
    tickets = service.create_task(trip, text('Book train tickets', 'Reservar passagens de trem'))
    tickets = service.update_task(trip, tickets.id, tickets.title,
        text('Leave on Friday afternoon and return on Sunday.\nCheck the departure times and save the tickets.',
             'Sair na sexta à tarde e voltar no domingo.\nConferir os horários e salvar as passagens.'),
        (date.today() + timedelta(days=3)).isoformat())
    pack = service.create_task(trip, text('Pack for the weekend', 'Preparar a mala'))
    service.update_task(trip, pack.id, pack.title,
                        text('Travel light and check the weather', 'Levar pouca bagagem e conferir a previsão'), None)
    service.create_subtask(trip, pack.id, text('Bring a rain jacket', 'Levar uma capa de chuva'))
    service.create_subtask(trip, pack.id, text('Charge the camera', 'Carregar a câmera'))
    itinerary = service.create_task(trip, text('Save the itinerary', 'Salvar o roteiro'))
    service.set_completed(trip, itinerary.id, True)

    return service, source, trip, tickets

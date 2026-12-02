from sqlalchemy import select
from sqlalchemy.orm import Session

from customer_service.models import Customer


def get_by_email(session: Session, email: str) -> Customer | None:
    return session.scalar(select(Customer).where(Customer.email == email))


def get_by_id(session: Session, customer_id: str) -> Customer | None:
    return session.get(Customer, customer_id)


def add(session: Session, customer: Customer) -> Customer:
    session.add(customer)
    session.flush()
    return customer

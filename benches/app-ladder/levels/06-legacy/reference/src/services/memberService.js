'use strict';

/**
 * Members: joining, the member list, one member with their loans and fines.
 */

const { NotFoundError, ConflictError } = require('../lib/errors');
const validate = require('../lib/validate');

function createMemberService({ memberRepository, loanRepository, bookRepository, fineService, clock }) {
  /** Fines of returned loans that are not paid yet. */
  function unpaidFines(loans) {
    return loans
      .filter((l) => l.returnedOn && l.fineCents > 0 && !l.finePaid)
      .reduce((sum, l) => sum + l.fineCents, 0);
  }

  async function listMembers() {
    const members = await memberRepository.findAll();
    members.sort((a, b) => a.name.localeCompare(b.name, 'en', { sensitivity: 'base' }) || a.id - b.id);
    const out = [];
    for (const member of members) {
      const loans = await loanRepository.findByMember(member.id);
      out.push({
        ...member,
        activeLoans: loans.filter((l) => !l.returnedOn).length,
        unpaidCents: unpaidFines(loans),
      });
    }
    return out;
  }

  async function getMember(id) {
    const member = await memberRepository.findById(validate.id(id, 'member'));
    if (!member) throw new NotFoundError('No such member.');
    const today = clock.today();
    const loans = await loanRepository.findByMember(member.id);
    const withBooks = [];
    for (const loan of loans.sort((a, b) => b.id - a.id)) {
      withBooks.push({
        ...loan,
        book: await bookRepository.findById(loan.bookId),
        overdue: fineService.isOverdue(loan, today),
        accruedCents: fineService.accruedFine(loan, today),
      });
    }
    return {
      ...member,
      loans: withBooks,
      activeLoans: withBooks.filter((l) => !l.returnedOn),
      pastLoans: withBooks.filter((l) => l.returnedOn),
      unpaidCents: unpaidFines(loans),
    };
  }

  async function addMember(input) {
    const member = {
      name: validate.requiredText(input.name, 'Name'),
      email: validate.email(input.email),
      joinedOn: clock.today(),
    };
    if (await memberRepository.findByEmail(member.email)) {
      throw new ConflictError('A member with this email already exists.');
    }
    return memberRepository.insert(member);
  }

  /** Marks every unpaid fine of the member as paid. Returns the amount paid. */
  async function payFines(id) {
    const member = await memberRepository.findById(validate.id(id, 'member'));
    if (!member) throw new NotFoundError('No such member.');
    const loans = await loanRepository.findByMember(member.id);
    let paid = 0;
    for (const loan of loans) {
      if (loan.returnedOn && loan.fineCents > 0 && !loan.finePaid) {
        await loanRepository.update(loan.id, { finePaid: true });
        paid += loan.fineCents;
      }
    }
    return paid;
  }

  return { listMembers, getMember, addMember, payFines, unpaidFines };
}

module.exports = { createMemberService };

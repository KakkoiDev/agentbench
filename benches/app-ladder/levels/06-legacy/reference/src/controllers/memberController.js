'use strict';

const { page, redirect } = require('../lib/http');
const views = require('../views/memberViews');

function createMemberController({ memberService, clock }) {
  return {
    async index() {
      const members = await memberService.listMembers();
      return page(views.memberList({ members }));
    },

    async newForm() {
      return page(views.memberForm());
    },

    async create(ctx) {
      const member = await memberService.addMember({ name: ctx.form.name, email: ctx.form.email });
      return redirect(`/members/${member.id}`);
    },

    async show(ctx) {
      const member = await memberService.getMember(ctx.params.id);
      return page(views.memberPage({ member, today: clock.today() }));
    },

    async payFines(ctx) {
      await memberService.payFines(ctx.params.id);
      return redirect(`/members/${ctx.params.id}`);
    },
  };
}

module.exports = { createMemberController };

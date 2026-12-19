/** @odoo-module **/

import { registerPatch } from '@mail/model/model_core';
import { attr, one } from '@mail/model/model_field';

registerPatch({
    name: 'Message',
    recordMethods: {
        async _processAICommand() {
            const body = this.body;
            if (!body || typeof body !== 'string') {
                return;
            }
            
            if (body.startsWith('@AI ') || body.includes('@AI Assistant')) {
                const query = body.replace('@AI Assistant', '').replace('@AI', '').trim();
                if (query) {
                    try {
                        const response = await this.env.services.rpc({
                            route: '/ai/chat',
                            params: {
                                message: query,
                                channel_id: this.originThread ? this.originThread.id : null,
                            },
                        });
                        
                        if (response.success && response.response) {
                            this.originThread.post({
                                body: response.response,
                                message_type: 'comment',
                                author_id: response.bot_id,
                            });
                        }
                    } catch (error) {
                        console.error('AI Assistant error:', error);
                        this.originThread.post({
                            body: 'Sorry, I encountered an error processing your request.',
                            message_type: 'comment',
                        });
                    }
                }
            }
        },
    },
    fields: {
        isAIMessage: attr({
            compute() {
                return this.author && this.author.name === 'AI Assistant';
            },
        }),
    },
});

registerPatch({
    name: 'Thread',
    recordMethods: {
        async postMessage(params) {
            const result = await this._super(params);
            
            if (params.body && (params.body.includes('@AI') || params.body.includes('@AI Assistant'))) {
                const message = this.messages.find(m => m.id === result.id);
                if (message) {
                    await message._processAICommand();
                }
            }
            
            return result;
        },
    },
});
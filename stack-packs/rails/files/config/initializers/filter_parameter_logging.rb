# Adapted from the Rails application template, Copyright (c) David Heinemeier Hansson (MIT); see stack-packs/THIRD_PARTY_NOTICES.md in Buildstrata.
# Be sure to restart your server when you modify this file.

# Parameters masked in logs and error reports, matched partly (passw matches password): Rails' own list, plus
# authorization, cookie and phone. See the ActiveSupport::ParameterFilter documentation for the notations.
Rails.application.config.filter_parameters += [
  :passw, :email, :secret, :token, :_key, :crypt, :salt, :certificate, :otp, :ssn, :cvv, :cvc,
  :authorization, :cookie, :phone
]
